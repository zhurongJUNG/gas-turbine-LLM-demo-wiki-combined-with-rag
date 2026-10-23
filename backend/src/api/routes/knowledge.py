"""模型与知识库 API — 小模型接口注册、知识库管理、Wiki 知识体系。"""

import httpx
import os
import shutil
from datetime import datetime
from fastapi import APIRouter, UploadFile, File, Form, Request, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Optional

from src.data.expert_rules_data import EXPERT_RULES, CAUSAL_GRAPH

router = APIRouter()

# Mock 小模型 API 注册数据
MODEL_APIS = [
    {"id": "M001", "name": "预警诊断模型", "url": "http://192.168.1.100:8001/api/warning", "method": "POST", "input_params": ["unit_id", "parameters"], "output_format": "warning_list", "status": "online", "last_check": "2026-05-10 09:00:00"},
    {"id": "M002", "name": "能效分析模型", "url": "http://192.168.1.100:8002/api/efficiency", "method": "POST", "input_params": ["unit_id", "time_range"], "output_format": "efficiency_report", "status": "online", "last_check": "2026-05-10 09:00:00"},
    {"id": "M003", "name": "耗差分析模型", "url": "http://192.168.1.100:8003/api/loss", "method": "POST", "input_params": ["unit_id", "time_range"], "output_format": "loss_report", "status": "online", "last_check": "2026-05-10 09:00:00"},
    {"id": "M004", "name": "对标分析模型", "url": "http://192.168.1.100:8004/api/benchmark", "method": "POST", "input_params": ["unit_id", "peer_group"], "output_format": "benchmark_report", "status": "offline", "last_check": "2026-05-10 08:55:00"},
]

# Mock 知识库数据 — 包含完整专业内容
KNOWLEDGE_BASE = {
    "maintenance": [
        {
            "id": "K001",
            "title": "压气机叶片积垢在线清洗规程",
            "category": "压气机",
            "type": "检修规程",
            "equipment": "压气机叶片（静叶/动叶）",
            "severity": "中",
            "keywords": ["压气机", "叶片", "积垢", "在线清洗", "离线清洗"],
            "symptoms": "压气机出口压力 P2 持续下降超过 0.05 MPa；压气机等熵效率低于设计值 2% 以上；空气流量下降明显；机组在同负荷下燃料消耗增加。运行中可观察到压气机出口温度 T2 偏高（相同压比下熵增导致）。",
            "analysis": "压气机进口空气中的灰尘、油污、盐分等杂质在叶片表面沉积，导致叶片型线改变、流道截面积减小、表面粗糙度增加。积垢使气流分离提前发生，降低压气机效率和压比。沿海或工业污染区域运行的机组尤为严重。空气过滤器效率不足或维护不及时会加速积垢。",
            "solution": "1. 在线清洗：保持机组在 50%~70% 负荷运行，通过压气机进口清洗喷嘴注入清洗液（去离子水 + 专用清洗剂，按 1:20 比例配制），每次清洗持续 15~20 分钟，观察出口压力恢复情况。\n2. 离线清洗：停机冷却至 80°C 以下，拆除压气机上半缸检查，用高压清洗枪逐级清洗叶片正反面，重点清理叶根和叶冠积垢区域。\n3. 清洗后需做动平衡校验，首次启动后监测振动值变化。\n4. 若积垢严重（效率下降 > 5%），建议停机进行全面离线清洗。",
            "prevention": "1. 定期检查和更换空气过滤器滤芯（一般 2000~4000 小时更换周期）。\n2. 每季度执行一次在线清洗，高粉尘环境下缩短为每月一次。\n3. 监控压气机效率趋势，建立效率-压比基准线，偏离超过 2% 即启动清洗流程。\n4. 安装环境监测设备，在大气污染高发期提前安排清洗。",
            "updated": "2026-04-15",
            "source": "manual",
            "content_type": "text",
        },
        {
            "id": "K002",
            "title": "燃烧器喷嘴堵塞故障诊断与处理",
            "category": "燃烧室",
            "type": "故障诊断",
            "equipment": "燃烧器燃料喷嘴（DLN 燃烧器）",
            "severity": "高",
            "keywords": ["燃烧器", "喷嘴", "堵塞", "压差", "DLN", "NOx"],
            "symptoms": "燃烧室出口各热电偶温度分布不均匀性增大，分散度超过设计允许值（通常 ±30°C）；排烟 CO 排放突然升高；NOx 排放异常波动；燃料母管压力升高但天然气瞬时流量不变或下降；燃烧脉动（动态压力）幅值增大，可能触发燃烧监测保护。",
            "analysis": "喷嘴堵塞通常由以下原因引起：\n1. 天然气中携带的粉尘、铁锈、管道施工残留物在喷嘴小孔处积聚。\n2. 燃气调压站过滤精度不足或滤芯破损。\n3. 长期低负荷运行导致喷嘴出口温度低，燃气中的重烃组分凝结附着。\n4. 检修后管道吹扫不彻底。堵塞导致该喷嘴对应的燃料分配不均，局部燃烧温度偏离设计值，引起热应力增大和排放恶化。",
            "solution": "1. 紧急处理：降低负荷至 50% 以下，观察温度分散度是否改善。若改善，确认喷嘴堵塞。\n2. 在线处理：利用机组停备期间，通过燃料管路反吹口引入高压氮气进行反吹疏通。\n3. 停机处理：拆卸堵塞喷嘴，用超声波清洗设备清洗喷嘴内部流道。对于 DLN 燃烧器，需同时检查预混旋流器是否堵塞。\n4. 更换损坏喷嘴：若喷嘴孔径已变形或内壁损伤，需更换新喷嘴（建议备 2~3 支备件）。\n5. 系统清洗：清洗完成后，检查燃料管路调压站至喷嘴前所有过滤器。",
            "prevention": "1. 确保燃料气调压站过滤精度达到 5μm 以下，定期更换滤芯。\n2. 每次检修后严格执行燃料管路吹扫程序。\n3. 监控燃料母管压差趋势，超过基准值 10% 时安排检查。\n4. 避免长期极低负荷运行（< 30% 额定负荷）。\n5. 定期化验天然气组分，关注重烃含量变化。",
            "updated": "2026-04-20",
            "source": "manual",
            "content_type": "text",
        },
        {
            "id": "K003",
            "title": "透平叶片高温氧化与裂纹无损检测标准",
            "category": "透平",
            "type": "检测标准",
            "equipment": "透平一级/二级动叶、静叶",
            "severity": "高",
            "keywords": ["透平", "叶片", "裂纹", "无损检测", "高温氧化", "TBC"],
            "symptoms": "透平出口温度 T4 分布出现局部热点（某热电偶偏高 20°C 以上）；振动值在暖机阶段异常升高；透平效率持续下降。内窥镜检查可见叶片表面热障涂层（TBC）剥落、叶尖间隙增大、前缘出现微裂纹。",
            "analysis": "透平叶片长期在 1100~1300°C 高温燃气环境下工作，承受高温氧化、热疲劳和蠕变三重损伤。叶片表面的热障涂层（TBC）在热循环作用下产生热应力，导致涂层开裂和剥落。剥落后基体合金直接暴露于高温燃气中，加速氧化和裂纹萌生。裂纹通常从叶片前缘、尾缘或冷却孔边缘开始扩展。透平一级叶片承受温度最高，是最易失效的部位。",
            "solution": "1. 无损检测方法：\n   - 荧光渗透检测（FPI）：检测叶片表面开口裂纹，灵敏度 0.1mm。\n   - 涡流检测：检测近表面裂纹和涂层厚度变化。\n   - 工业内窥镜：检查叶片内部冷却通道堵塞和表面状况。\n   - X 射线检测：对重点怀疑区域进行体积型缺陷检测。\n2. 评估标准：\n   - 裂纹长度 < 2mm 且非关键部位：可继续运行，缩短检测周期至 2000 小时。\n   - 裂纹长度 2~5mm：在下个检修窗口更换叶片。\n   - 裂纹长度 > 5mm 或位于叶根/榫槽：立即更换，禁止继续运行。\n   - TBC 面积剥落 > 10%：安排重新喷涂或更换叶片。",
            "prevention": "1. 严格控制透平进口温度 T3 不超过设计允许上限。\n2. 优化启停速率，避免急剧温度变化造成热冲击。\n3. 每 8000 小时（约 1 年）安排一次内窥镜检查。\n4. 建立叶片寿命管理系统，记录每片叶片的累计运行时间和启停次数。\n5. 监控冷却空气压力，确保叶片内部冷却有效。",
            "updated": "2026-03-10",
            "source": "manual",
            "content_type": "text",
        },
        {
            "id": "K004",
            "title": "燃气轮机大修周期与关键检修项目清单",
            "category": "整机",
            "type": "检修规程",
            "equipment": "燃气轮机整机（含压气机、燃烧室、透平、发电机）",
            "severity": "中",
            "keywords": ["大修", "周期", "检修项目", "燃烧检验", "热通道"],
            "symptoms": "运行指标全面偏离设计值：热耗率上升超过 5%，联合循环效率下降 3% 以上，各部件效率持续劣化且在线维护无法恢复。累计运行达到检修周期（燃烧检验 8000h / 热通道检验 24000h / 大修 48000h）。",
            "analysis": "燃气轮机检修分为三个等级：\n1. 燃烧检验（CI，8000 小时）：检查燃烧器、火焰筒、过渡段等燃烧室部件。\n2. 热通道检验（HGP，24000 小时）：覆盖燃烧检验全部内容，增加透平叶片、喷嘴环检查。\n3. 大修（MI，48000 小时）：全机解体检查，包括压气机叶片、转子、轴承、气缸等全部部件。检修周期的制定基于制造商推荐的等效运行小时数，需综合考虑实际运行工况（燃料类型、启停次数、负荷变化率）进行修正。",
            "solution": "大修主要项目清单：\n1. 压气机：叶片清洗/更换、入口导叶（IGV）执行机构校验、气缸中分面密封检查。\n2. 燃烧室：燃烧器喷嘴清洗/更换、火焰筒检查、过渡段裂纹检查与补焊、燃料分配阀校验。\n3. 透平：各级叶片无损检测、叶片更换（达到寿命上限）、热障涂层重新喷涂、叶尖间隙测量与调整。\n4. 转子：轴承间隙测量、轴颈检查、动平衡校验、联轴器对中。\n5. 密封系统：所有迷宫密封和碳环密封间隙检查与更换。\n6. 控制系统：传感器校验、伺服阀特性试验、保护定值校验。\n7. 发电机：绕组绝缘测试、冷却系统检查、励磁碳刷更换。\n8. 辅机系统：润滑油系统清洗、液压油系统滤芯更换、冷却水系统化学清洗。",
            "prevention": "1. 严格执行制造商推荐的检修周期，不超期运行。\n2. 建立完整的设备台账和检修档案。\n3. 每次检修后进行全套性能试验，建立修后基准数据。\n4. 制定备件储备计划，关键备件（叶片、轴承、密封件）提前 6 个月采购。\n5. 检修过程中执行严格的质量控制和验收标准。",
            "updated": "2026-05-01",
            "source": "manual",
            "content_type": "text",
        },
        {
            "id": "K005",
            "title": "发电机轴承振动异常诊断处理案例",
            "category": "发电机",
            "type": "处理案例",
            "equipment": "发电机前后轴承（#1/#2 轴承）",
            "severity": "高",
            "keywords": ["振动", "轴承", "轴向", "垂向", "动平衡", "不对中"],
            "symptoms": "振动_轴向或振动_垂向持续超过 4.5 mm/s 报警值；振动频谱分析显示 1 倍频（1X）分量为主（不平衡）或 2 倍频（2X）分量为主（不对中）；振动值随转速变化明显；轴承温度可能同时升高。",
            "analysis": "振动异常是燃气轮机最常见的机械故障之一，主要原因按概率排序：\n1. 转子质量不平衡（约占 40%）：叶片磨损/断裂、积垢脱落不均、平衡块松动。\n2. 轴系不对中（约占 25%）：热膨胀导致基础标高变化、联轴器对中超差、管道热膨胀力传递。\n3. 轴承故障（约占 15%）：巴氏合金磨损、油膜振荡、润滑油品质劣化。\n4. 结构共振（约占 10%）：支撑刚度变化、基础松动。\n5. 其他（约占 10%）：电磁激振、热弯曲等。频谱分析是定位振动原因的关键手段。",
            "solution": "1. 频谱分析定位：\n   - 1X 为主 → 质量不平衡 → 安排现场动平衡。\n   - 2X 为主 → 不对中 → 检查并重新对中联轴器。\n   - 0.42~0.48X 出现 → 油膜涡动/振荡 → 调整轴承间隙和润滑油参数。\n   - 宽频随机振动 → 轴承损伤 → 安排更换轴承。\n2. 紧急处理：振动超跳闸值（通常 11 mm/s）立即停机。振动在报警值和跳闸值之间，降低负荷并安排检修。\n3. 现场动平衡：在透平端和发电机端分别加重，目标将振动值降至 2.8 mm/s 以下。\n4. 联轴器对中：使用激光对中仪，确保冷态对中值预留热膨胀补偿量。",
            "prevention": "1. 每日巡检记录振动趋势，建立振动基准数据库。\n2. 定期进行油样光谱分析，监控轴承磨损金属元素含量。\n3. 每 8000 小时检查轴承间隙和巴氏合金表面状况。\n4. 严格控制润滑油温度和压力在正常范围内。\n5. 避免机组在临界转速区间长时间停留。",
            "updated": "2026-04-28",
            "source": "manual",
            "content_type": "text",
        },
        {
            "id": "K006",
            "title": "余热锅炉受热面管束泄漏应急处理规程",
            "category": "余热锅炉",
            "type": "检修规程",
            "equipment": "HRB 高压蒸发器/过热器管束",
            "severity": "高",
            "keywords": ["余热锅炉", "管束泄漏", "爆管", "给水品质", "蒸汽温度"],
            "symptoms": "HRB 出口烟温异常升高（给水泄漏导致蒸汽量减少、换热面积减小）；主蒸汽流量异常波动；HRB 蒸汽压力不稳定；给水流量与蒸汽流量不平衡（给水 > 蒸汽 + 排污）；可能听到炉内有异响（蒸汽喷射声）；烟囱冒白烟加重。",
            "analysis": "管束泄漏主要原因：\n1. 给水品质不合格导致管内壁结垢和腐蚀，局部过热→蠕变→泄漏。\n2. 烟气侧腐蚀：低温区域（省煤器/蒸发器）露点腐蚀，高温区域（过热器）高温氧化。\n3. 热疲劳：频繁启停导致管壁交变热应力，管子与管板焊缝处开裂。\n4. 振动疲劳：烟气横向冲刷管束引起卡门涡街激振，长期导致管子疲劳断裂。\n5. 制造缺陷：管材夹杂、焊缝未熔合等制造遗留问题。",
            "solution": "1. 紧急处置：\n   - 立即降低燃气轮机负荷至最低稳定运行负荷。\n   - 关闭泄漏管束所在回路的给水隔离阀。\n   - 开启紧急放水阀，防止水位过高进入透平。\n   - 监控排烟温度，若超限则停机。\n2. 临时堵管：停炉冷却后，对泄漏管两端安装管塞（堵管率不超过 10% 可继续运行）。\n3. 水压试验：对整台锅炉进行 1.25 倍工作压力的水压试验，检查所有管束。\n4. 管子更换：割除泄漏管段，更换新管并焊接。焊接后进行 100% 射线检测。\n5. 化学清洗：若因结垢导致泄漏，更换管束后需对整个回路进行化学清洗。",
            "prevention": "1. 严格控制给水品质：pH 9.2~9.6、电导率 < 10 μS/cm、溶解氧 < 7 ppb。\n2. 每次检修进行管壁测厚，壁厚减薄超过 30% 的管子预防性更换。\n3. 定期进行给水和炉水化学监督化验。\n4. 优化启停曲线，控制管壁温度变化率 < 2°C/min。\n5. 安装声学泄漏监测系统，实现早期泄漏预警。",
            "updated": "2026-05-05",
            "source": "manual",
            "content_type": "text",
        },
    ],
    "expert_rules": EXPERT_RULES,
    "vector_kb_sources": [
        {
            "id": "V001",
            "name": "燃机运维向量知识库",
            "retrieve_url": "http://192.168.1.93:43425/retrieve",
            "ocr_url": "http://192.168.7.6:32281/file_parse",
            "minio_url": "http://192.168.111.4:39000",
            "minio_bucket": "mineru",
            "doc_count": 1240,
            "status": "disconnected",
            "default_final_top_k": 10,
            "default_hyde_mode": False,
            "default_query_decomposition_mode": False,
        },
    ],
    "causal_graph": CAUSAL_GRAPH,
}


@router.get("/models")
async def get_models():
    """获取已注册的小模型 API 列表。"""
    return {"models": MODEL_APIS, "total": len(MODEL_APIS)}


@router.post("/models")
async def register_model():
    """注册新的小模型 API。"""
    return {"success": True, "message": "模型注册成功"}


@router.get("/models/{model_id}/health")
async def check_model_health(model_id: str):
    """检查小模型 API 健康状态。"""
    model = next((m for m in MODEL_APIS if m["id"] == model_id), None)
    if model is None:
        return {"error": "模型不存在"}
    return {"id": model_id, "status": model["status"], "last_check": model["last_check"]}


@router.post("/models/{model_id}/test")
async def test_model_connection(model_id: str):
    """联通测试 — 向模型 API 发送探测请求，返回连通性和延迟。"""
    model = next((m for m in MODEL_APIS if m["id"] == model_id), None)
    if model is None:
        return {"success": False, "error": "模型不存在"}

    url = model["url"]
    method = model.get("method", "POST").upper()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            import time
            start = time.monotonic()
            if method == "GET":
                resp = await client.get(url)
            else:
                resp = await client.post(url, json={}, timeout=5.0)
            latency_ms = round((time.monotonic() - start) * 1000, 1)

        is_success = 200 <= resp.status_code < 300
        model["status"] = "online" if is_success else "offline"
        model["last_check"] = now_str
        return {
            "success": is_success,
            "status_code": resp.status_code,
            "latency_ms": latency_ms,
            "last_check": now_str,
            "message": "联通成功" if is_success else f"返回状态码 {resp.status_code}",
        }
    except httpx.ConnectError:
        model["status"] = "offline"
        model["last_check"] = now_str
        return {"success": False, "error": "连接失败，目标服务不可达", "last_check": now_str}
    except httpx.TimeoutException:
        model["status"] = "offline"
        model["last_check"] = now_str
        return {"success": False, "error": "连接超时（5s）", "last_check": now_str}
    except Exception as e:
        model["status"] = "offline"
        model["last_check"] = now_str
        return {"success": False, "error": str(e), "last_check": now_str}


@router.get("/knowledge/maintenance")
async def get_maintenance_knowledge(category: str = None):
    """获取技术知识条目。"""
    items = KNOWLEDGE_BASE["maintenance"]
    if category:
        items = [k for k in items if k["category"] == category]
    return {"items": items, "total": len(items)}


@router.post("/knowledge/maintenance")
async def add_maintenance_knowledge(
    title: str = Form(...),
    category: str = Form(...),
    type: str = Form(...),
    keywords: str = Form(""),
    file: Optional[UploadFile] = File(None),
):
    """添加技术知识条目（支持文本 + 文件上传）。"""
    import os
    new_id = f"K{str(len(KNOWLEDGE_BASE['maintenance']) + 1).zfill(3)}"
    content_type = "text"
    file_info = ""
    if file and file.filename:
        content_type = "document"
        file_info = f" (附件: {file.filename})"

    entry = {
        "id": new_id,
        "title": title + file_info,
        "category": category,
        "type": type,
        "keywords": [k.strip() for k in keywords.split(",") if k.strip()],
        "updated": datetime.now().strftime("%Y-%m-%d"),
        "source": "upload" if file else "manual",
        "content_type": content_type,
    }
    KNOWLEDGE_BASE["maintenance"].append(entry)
    return {"success": True, "id": new_id, "message": "知识条目已添加"}


@router.get("/knowledge/rules")
async def get_expert_rules():
    """获取专家规则条目（JSON 持久化，首次从内置规则迁移）。"""
    return {"rules": _expert_rule_store().list_all(), "total": len(_expert_rule_store().list_all())}


# ---------------- 专家规则持久化存储（data/expert_rules.json） ----------------

class _ExpertRuleStore:
    """专家规则 JSON 存储：首次启动从内置 EXPERT_RULES 迁移，之后全部读写存储文件。"""

    def __init__(self):
        import json
        self._json = json
        self.path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data", "expert_rules.json"))
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        if not os.path.exists(self.path):
            with open(self.path, "w", encoding="utf-8") as f:
                self._json.dump(EXPERT_RULES, f, ensure_ascii=False, indent=2)

    def _load(self) -> list:
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                return self._json.load(f)
        except Exception:
            return list(EXPERT_RULES)

    def _save(self, rules: list):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            self._json.dump(rules, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)

    def list_all(self) -> list:
        return self._load()

    def next_id(self) -> str:
        """自增 ID：现有最大数字编号 + 1（R015 → R016）。"""
        rules = self._load()
        nums = [int(r["id"][1:]) for r in rules
                if isinstance(r.get("id"), str) and r["id"][1:].isdigit()]
        return f"R{(max(nums) + 1) if nums else 1:03d}"

    def create(self, payload: dict) -> dict:
        rules = self._load()
        new_id = (payload.get("id") or "").strip() or self.next_id()
        entry = {"id": new_id, **{k: v for k, v in payload.items() if k != "id"},
                 "confidence": float(payload.get("confidence", 0.8)),
                 "related_params": payload.get("related_params") or []}
        rules.append(entry)
        self._save(rules)
        return entry

    def rename(self, old_id: str, new_id: str) -> bool:
        rules = self._load()
        for i, r in enumerate(rules):
            if r["id"] == old_id:
                rules[i] = {**r, "id": new_id}
                self._save(rules)
                return True
        return False

    def update(self, rule_id: str, payload: dict) -> dict | None:
        rules = self._load()
        for i, r in enumerate(rules):
            if r["id"] == rule_id:
                merged = {**r, **{k: v for k, v in payload.items() if k != "id"}}
                rules[i] = merged
                self._save(rules)
                return merged
        return None

    def delete(self, rule_id: str) -> bool:
        rules = self._load()
        before = len(rules)
        rules = [r for r in rules if r["id"] != rule_id]
        if len(rules) == before:
            return False
        self._save(rules)
        return True


_rule_store: _ExpertRuleStore | None = None


def _expert_rule_store() -> _ExpertRuleStore:
    global _rule_store
    if _rule_store is None:
        _rule_store = _ExpertRuleStore()
    return _rule_store


class ExpertRulePayload(BaseModel):
    id: str = ""              # 留空自动生成（R+自增）；填写则校验唯一
    name: str = ""
    condition: str = ""
    conclusion: str = ""
    confidence: float = 0.8
    severity: str = "中"
    related_params: list = []
    recommended_actions: str = ""
    symptom_tag: str = ""
    subsystem_tag: str = ""
    root_cause_tag: str = ""
    trigger_rule_id: str = ""


@router.post("/knowledge/rules")
async def create_expert_rule(payload: ExpertRulePayload):
    """新增专家规则（持久化）。ID 留空自动生成（现有最大编号+1），填写则校验唯一。"""
    from fastapi import HTTPException
    rules = _expert_rule_store().list_all()
    new_id = (payload.id or "").strip() or _expert_rule_store().next_id()
    if any(r["id"] == new_id for r in rules):
        raise HTTPException(409, f"规则 ID 「{new_id}」已存在")
    data = payload.model_dump()
    data["id"] = new_id
    return _expert_rule_store().create(data)


@router.put("/knowledge/rules/{rule_id}")
async def update_expert_rule(rule_id: str, payload: ExpertRulePayload):
    """修改专家规则（含 ID、因果标签）。"""
    from fastapi import HTTPException
    store = _expert_rule_store()
    new_id = (payload.id or "").strip() or rule_id
    if new_id != rule_id:
        # 改 ID：校验新 ID 不与其他规则冲突，且新 ID 不存在才允许
        if any(r["id"] == new_id for r in store.list_all()):
            raise HTTPException(409, f"规则 ID 「{new_id}」已被占用")
        if not store.rename(rule_id, new_id):
            raise HTTPException(404, "原规则不存在")
    updated = store.update(new_id, payload.model_dump())
    if updated is None:
        raise HTTPException(404, "规则不存在")
    return updated


@router.delete("/knowledge/rules/{rule_id}")
async def delete_expert_rule(rule_id: str):
    """删除专家规则。"""
    if not _expert_rule_store().delete(rule_id):
        from fastapi import HTTPException
        raise HTTPException(404, "规则不存在")
    return {"success": True}


@router.get("/knowledge/vector-sources")
async def get_vector_kb_sources():
    """获取已接入的外部向量知识库列表。"""
    return {"sources": KNOWLEDGE_BASE["vector_kb_sources"], "total": len(KNOWLEDGE_BASE["vector_kb_sources"])}


@router.post("/knowledge/vector-sources")
async def add_vector_kb_source(body: dict):
    """接入新的外部向量知识库。"""
    new_id = f"V{str(len(KNOWLEDGE_BASE['vector_kb_sources']) + 1).zfill(3)}"
    entry = {
        "id": new_id,
        "name": body.get("name", ""),
        "retrieve_url": body.get("retrieve_url", ""),
        "ocr_url": body.get("ocr_url", ""),
        "minio_url": body.get("minio_url", ""),
        "minio_bucket": body.get("minio_bucket", "mineru"),
        "doc_count": 0,
        "status": "disconnected",
        "default_final_top_k": body.get("default_final_top_k", 10),
        "default_hyde_mode": body.get("default_hyde_mode", False),
        "default_query_decomposition_mode": body.get("default_query_decomposition_mode", False),
    }
    KNOWLEDGE_BASE["vector_kb_sources"].append(entry)
    return {"success": True, "id": new_id, "message": "向量知识库已接入"}


@router.delete("/knowledge/vector-sources/{source_id}")
async def delete_vector_kb_source(source_id: str):
    """删除向量知识库接入。"""
    sources = KNOWLEDGE_BASE["vector_kb_sources"]
    idx = next((i for i, s in enumerate(sources) if s["id"] == source_id), None)
    if idx is None:
        return {"success": False, "error": "向量知识库不存在"}
    sources.pop(idx)
    return {"success": True, "message": "已删除"}


@router.post("/knowledge/vector-sources/{source_id}/test")
async def test_vector_kb_connection(source_id: str):
    """测试向量知识库联通性 — 向 retrieve_url 发送探测请求。"""
    source = next((s for s in KNOWLEDGE_BASE["vector_kb_sources"] if s["id"] == source_id), None)
    if source is None:
        return {"success": False, "error": "向量知识库不存在"}

    retrieve_url = source.get("retrieve_url", "")
    if not retrieve_url:
        return {"success": False, "error": "未配置检索接口地址", "status": "disconnected"}

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    import time
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            start = time.monotonic()
            # 用一个最简 query 测试连通性
            resp = await client.post(retrieve_url, json={"query": "test", "final_top_k": 1}, timeout=10.0)
            latency_ms = round((time.monotonic() - start) * 1000, 1)

        is_success = 200 <= resp.status_code < 300
        source["status"] = "connected" if is_success else "disconnected"
        return {
            "success": is_success,
            "latency_ms": latency_ms,
            "status": source["status"],
            "last_check": now_str,
            "message": "联通成功" if is_success else f"返回状态码 {resp.status_code}",
        }
    except httpx.ConnectError:
        source["status"] = "disconnected"
        return {"success": False, "error": "连接失败，目标服务不可达", "status": "disconnected", "last_check": now_str}
    except httpx.TimeoutException:
        source["status"] = "disconnected"
        return {"success": False, "error": "连接超时（10s）", "status": "disconnected", "last_check": now_str}
    except Exception as e:
        source["status"] = "disconnected"
        return {"success": False, "error": str(e), "status": "disconnected", "last_check": now_str}


# -------------------------------------------------------------------------
# 向量知识库 — 检索代理 & 问答
# -------------------------------------------------------------------------


def _find_vector_source(source_id: str) -> dict | None:
    return next((s for s in KNOWLEDGE_BASE["vector_kb_sources"] if s["id"] == source_id), None)


@router.post("/knowledge/vector-sources/{source_id}/retrieve")
async def vector_retrieve(source_id: str, body: dict):
    """代理向量检索请求到外部 Milvus 检索接口。"""
    source = _find_vector_source(source_id)
    if source is None:
        return JSONResponse(status_code=404, content={"error": "向量知识库不存在"})

    retrieve_url = source.get("retrieve_url", "")
    if not retrieve_url:
        return JSONResponse(status_code=400, content={"error": "未配置检索接口地址"})

    query = body.get("query", "")
    if not query:
        return JSONResponse(status_code=400, content={"error": "请输入查询内容"})

    # 构建检索参数 — 仅传递非空值
    params: dict = {"query": query}
    optional_keys = [
        "tags", "tag_match_all", "debug_mode", "hyde_mode",
        "query_decomposition_mode", "doc_sources", "chunks_per_doc",
        "text_min_length", "final_top_k", "max_similarity", "user_id",
    ]
    for key in optional_keys:
        if key in body and body[key] is not None:
            params[key] = body[key]

    # 回退到 source 级别的默认配置
    if "final_top_k" not in params and source.get("default_final_top_k"):
        params["final_top_k"] = source["default_final_top_k"]
    if "hyde_mode" not in params and source.get("default_hyde_mode"):
        params["hyde_mode"] = source["default_hyde_mode"]
    if "query_decomposition_mode" not in params and source.get("default_query_decomposition_mode"):
        params["query_decomposition_mode"] = source["default_query_decomposition_mode"]

    import time
    start = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(retrieve_url, json=params, timeout=30.0)
            resp.raise_for_status()
        data = resp.json()
        elapsed = round((time.monotonic() - start) * 1000)
        results = data.get("results", [])
        return {"results": results, "total": len(results), "latency_ms": elapsed}
    except httpx.ConnectError:
        return JSONResponse(status_code=502, content={"error": "检索服务不可达"})
    except httpx.TimeoutException:
        return JSONResponse(status_code=504, content={"error": "检索服务超时（30s）"})
    except httpx.HTTPStatusError as e:
        return JSONResponse(status_code=502, content={"error": f"检索服务返回 {e.response.status_code}"})
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.post("/knowledge/vector-sources/{source_id}/qa")
async def vector_qa(source_id: str, body: dict):
    """向量知识库问答 — 检索 + LLM 综合回答。"""
    source = _find_vector_source(source_id)
    if source is None:
        return JSONResponse(status_code=404, content={"error": "向量知识库不存在"})

    query = body.get("query", "")
    if not query:
        return {"answer": "请输入问题", "chunks": [], "processing_time_ms": 0}

    # 1. 调用 retrieve 获取上下文
    import time
    start = time.monotonic()
    retrieve_resp = await vector_retrieve(source_id, body)

    # retrieve 可能返回 JSONResponse（错误情况）
    if isinstance(retrieve_resp, JSONResponse):
        return {
            "answer": "检索服务异常，请检查知识库配置和联通状态。",
            "chunks": [],
            "processing_time_ms": round((time.monotonic() - start) * 1000),
        }

    chunks = retrieve_resp.get("results", [])
    if not chunks:
        return {
            "answer": "未检索到相关内容，请尝试更换关键词或调整检索参数。",
            "chunks": [],
            "processing_time_ms": round((time.monotonic() - start) * 1000),
        }

    # 2. 构建上下文 + LLM 生成回答
    context_parts = []
    for i, c in enumerate(chunks[:10], 1):
        src = c.get("source", "未知来源")
        title = c.get("title", "")
        score = c.get("score", 0)
        text = c.get("text", "")
        context_parts.append(f"[片段{i}] 来源: {src} | 章节: {title} | 相关度: {score:.3f}\n{text}")
    context = "\n\n---\n\n".join(context_parts)

    system_prompt = (
        "你是燃气轮机智能运维专家。请基于以下从向量知识库中检索到的片段回答用户问题。\n"
        "要求：\n"
        "1. 综合所有相关片段给出准确、完整的回答\n"
        "2. 在回答中标注信息来源（如「根据《xxx》文档...」）\n"
        "3. 如果片段内容不足以回答问题，请明确指出\n"
        "4. 使用 markdown 格式组织回答"
    )
    user_message = f"检索到的知识库片段：\n\n{context}\n\n---\n\n用户问题：{query}"

    try:
        from src.services.llm_factory import create_chat_model
        from langchain_core.messages import SystemMessage, HumanMessage

        llm = create_chat_model("wiki", timeout=120)
        response = await llm.ainvoke([
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_message),
        ])
        answer = response.content
    except Exception as e:
        # LLM 不可用时，直接返回检索片段摘要
        answer = "LLM 服务暂不可用，以下为检索到的原始片段：\n\n"
        for i, c in enumerate(chunks[:5], 1):
            answer += f"**{i}. {c.get('title', '未知标题')}** (来源: {c.get('source', '未知')})\n"
            answer += c.get("text", "")[:300] + "...\n\n"
        answer += f"\n*[LLM 错误: {str(e)}]*"

    elapsed = round((time.monotonic() - start) * 1000)
    return {"answer": answer, "chunks": chunks, "processing_time_ms": elapsed}


@router.get("/knowledge/causal-graph")
async def get_causal_graph():
    """获取因果图定义。"""
    return KNOWLEDGE_BASE["causal_graph"]


# =========================================================================
# Wiki 知识库 API — 基于 Karpathy 知识管理范式
# =========================================================================


def _get_wiki_manager(request: Request):
    """从 app.state 获取 WikiManager 实例。"""
    return request.app.state.wiki_manager


@router.post("/knowledge/wiki/upload")
async def upload_wiki_document(
    request: Request,
    file: UploadFile = File(...),
    auto_generate: bool = Form(True),
):
    """上传文档到技术知识库 → 解析 → LLM 生成 wiki 词条（同步）。"""
    wiki_mgr = _get_wiki_manager(request)

    # 1. 保存文件到 raw/
    raw_dir = wiki_mgr.raw_dir
    safe_name = os.path.basename(file.filename or "unknown")
    file_path = os.path.join(raw_dir, safe_name)
    with open(file_path, "wb") as f:
        content = await file.read()
        f.write(content)

    if not auto_generate:
        wiki_mgr.append_log("文档上传", f"文件 {safe_name} 已存入 raw/，未自动生成词条")
        return {
            "success": True,
            "source_file": safe_name,
            "entries_created": 0,
            "entry_ids": [],
            "processing_time_ms": 0,
            "message": "文档已上传到 raw/ 目录，未自动生成 wiki 词条",
        }

    # 2. 解析文档
    from src.knowledge.document_parser import DocumentParser
    assets_dir = os.path.join(raw_dir, "assets")
    parser = DocumentParser(assets_dir)
    parsed = parser.parse(file_path)

    # 3. LLM 生成 wiki 词条
    from src.knowledge.wiki_generator import WikiGenerator
    generator = WikiGenerator(wiki_mgr)
    result = await generator.process_document(file_path, parsed)
    return result


@router.get("/knowledge/wiki/entries")
async def list_wiki_entries(
    request: Request,
    type: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    tag: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """列出 wiki 词条，支持筛选和分页。"""
    wiki_mgr = _get_wiki_manager(request)
    entries, total = wiki_mgr.list_entries(
        entry_type=type, category=category, tag=tag, search=search,
        page=page, page_size=page_size,
    )
    return {"entries": entries, "total": total, "page": page, "page_size": page_size}


@router.get("/knowledge/wiki/entries/{entry_id}")
async def get_wiki_entry(request: Request, entry_id: str):
    """获取单个 wiki 词条详情。"""
    wiki_mgr = _get_wiki_manager(request)
    entry = wiki_mgr.get_entry(entry_id)
    if not entry:
        return JSONResponse(status_code=404, content={"error": f"词条 {entry_id} 不存在"})
    return {
        "id": entry.id,
        "title": entry.title,
        "type": entry.type,
        "category": entry.category,
        "tags": entry.tags,
        "equipment": entry.frontmatter.get("equipment", ""),
        "severity": entry.frontmatter.get("severity", ""),
        "source_file": entry.frontmatter.get("source_file", ""),
        "concept_subcategory": entry.frontmatter.get("concept_subcategory", ""),
        "related_entries": entry.frontmatter.get("related_entries", []),
        "created": entry.frontmatter.get("created", ""),
        "updated": entry.frontmatter.get("updated", ""),
        "content": entry.content,
    }


@router.put("/knowledge/wiki/entries/{entry_id}")
async def update_wiki_entry(request: Request, entry_id: str, body: dict):
    """更新 wiki 词条。"""
    wiki_mgr = _get_wiki_manager(request)
    fm_updates = {}
    for key in ["title", "type", "category", "tags", "equipment", "severity", "concept_subcategory", "related_entries"]:
        if key in body:
            fm_updates[key] = body[key]
    content = body.get("content")
    entry = wiki_mgr.update_entry(entry_id, fm_updates, content)
    if not entry:
        return JSONResponse(status_code=404, content={"error": f"词条 {entry_id} 不存在"})
    wiki_mgr.append_log("词条更新", f"更新词条 {entry_id}: {entry.title}")
    return {"success": True, "id": entry_id}


@router.delete("/knowledge/wiki/entries/{entry_id}")
async def delete_wiki_entry(request: Request, entry_id: str):
    """删除 wiki 词条。"""
    wiki_mgr = _get_wiki_manager(request)
    ok = wiki_mgr.delete_entry(entry_id)
    if not ok:
        return JSONResponse(status_code=404, content={"error": f"词条 {entry_id} 不存在"})
    wiki_mgr.append_log("词条删除", f"删除词条 {entry_id}")
    return {"success": True, "id": entry_id}


@router.get("/knowledge/wiki/categories")
async def get_wiki_categories(request: Request):
    """获取所有分类。"""
    wiki_mgr = _get_wiki_manager(request)
    return {"categories": wiki_mgr.get_categories()}


@router.get("/knowledge/wiki/tags")
async def get_wiki_tags(request: Request):
    """获取所有标签。"""
    wiki_mgr = _get_wiki_manager(request)
    return {"tags": wiki_mgr.get_tags()}


@router.get("/knowledge/wiki/stats")
async def get_wiki_stats(request: Request):
    """获取 wiki 统计信息。"""
    wiki_mgr = _get_wiki_manager(request)
    return wiki_mgr.get_stats()


@router.get("/knowledge/wiki/index")
async def get_wiki_index(request: Request):
    """获取内容索引。"""
    wiki_mgr = _get_wiki_manager(request)
    return {"content": wiki_mgr.get_index()}


@router.get("/knowledge/wiki/log")
async def get_wiki_log(request: Request):
    """获取操作日志。"""
    wiki_mgr = _get_wiki_manager(request)
    return {"content": wiki_mgr.get_log()}


@router.post("/knowledge/wiki/qa")
async def wiki_qa(request: Request):
    """基于 wiki 知识库的问答。"""
    body = await request.json()
    query = body.get("query", "")
    if not query:
        return {"answer": "请输入问题", "citations": []}

    wiki_mgr = _get_wiki_manager(request)
    from src.knowledge.wiki_qa import WikiQA
    qa = WikiQA(wiki_mgr)
    result = await qa.answer(query)
    return result


@router.post("/knowledge/wiki/rebuild-index")
async def rebuild_wiki_index(request: Request):
    """重建 wiki 索引。"""
    wiki_mgr = _get_wiki_manager(request)
    wiki_mgr.rebuild_index()
    wiki_mgr.append_log("索引重建", "手动触发索引重建")
    return {"success": True, "message": "索引已重建"}


# =========================================================================
# Raw 文件查看
# =========================================================================


@router.get("/knowledge/wiki/raw-files")
async def list_raw_files(request: Request):
    """列出 raw/ 目录下所有文件。"""
    wiki_mgr = _get_wiki_manager(request)
    raw_dir = wiki_mgr.raw_dir
    files = []
    if not os.path.isdir(raw_dir):
        return {"files": [], "total": 0}
    for fname in sorted(os.listdir(raw_dir)):
        fpath = os.path.join(raw_dir, fname)
        if os.path.isdir(fpath):
            continue
        stat = os.stat(fpath)
        ext = os.path.splitext(fname)[1].lower()
        files.append({
            "name": fname,
            "size": stat.st_size,
            "modified": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M"),
            "type": ext.lstrip(".") or "unknown",
        })
    return {"files": files, "total": len(files)}


@router.get("/knowledge/wiki/raw-files/{filename:path}")
async def get_raw_file(request: Request, filename: str):
    """查看/下载 raw 文件。md 文件返回文本内容，其他返回文件流。"""
    from fastapi.responses import FileResponse as FR

    wiki_mgr = _get_wiki_manager(request)
    fpath = os.path.join(wiki_mgr.raw_dir, filename)
    if not os.path.isfile(fpath):
        return JSONResponse(status_code=404, content={"error": "文件不存在"})

    if filename.lower().endswith(".md"):
        with open(fpath, "r", encoding="utf-8") as f:
            content = f.read()
        return {"filename": filename, "content": content, "type": "markdown"}
    return FR(fpath, filename=os.path.basename(filename))


@router.get("/assets/{filename:path}")
async def get_asset_image(request: Request, filename: str):
    """提供知识库图片资源（knowledge/raw/assets/）。"""
    from fastapi.responses import FileResponse as FR

    wiki_mgr = _get_wiki_manager(request)
    assets_dir = os.path.join(wiki_mgr.raw_dir, "assets")
    fpath = os.path.join(assets_dir, filename)
    if not os.path.isfile(fpath):
        return JSONResponse(status_code=404, content={"error": "图片不存在", "filename": filename})
    ext = os.path.splitext(filename)[1].lower()
    media_types = {
        ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
        ".gif": "image/gif", ".svg": "image/svg+xml",
        ".webp": "image/webp",
    }
    media_type = media_types.get(ext)
    return FR(fpath, media_type=media_type)


# =========================================================================
# Wiki 知识图谱
# =========================================================================


@router.get("/knowledge/wiki/graph")
async def get_wiki_graph(request: Request):
    """返回 wiki 词条关系图谱数据。"""
    wiki_mgr = _get_wiki_manager(request)
    all_entries = wiki_mgr._scan_all_files()
    if not all_entries:
        return {"nodes": [], "edges": []}

    type_colors = {
        "content_summary": "#409eff",
        "entity": "#67c23a",
        "concept": "#e6a23c",
        "comparative": "#f56c6c",
        "overview": "#9b59b6",
    }
    type_labels = {
        "content_summary": "内容摘要",
        "entity": "实体词条",
        "concept": "概念词条",
        "comparative": "对比分析",
        "overview": "总览综述",
    }

    nodes = []
    for entry in all_entries:
        nodes.append({
            "id": entry.id,
            "name": entry.title,
            "type": entry.type,
            "category": entry.category,
            "color": type_colors.get(entry.type, "#909399"),
            "label": type_labels.get(entry.type, entry.type),
        })

    # 构建边：基于 tags 交集 + category + related_entries + source_file
    edge_set: dict[tuple, float] = {}
    n = len(all_entries)

    def add_edge(src: str, tgt: str, weight: float):
        key = (min(src, tgt), max(src, tgt))
        edge_set[key] = max(edge_set.get(key, 0), weight)

    for i in range(n):
        ei = all_entries[i]
        for j in range(i + 1, n):
            ej = all_entries[j]
            # tags 交集
            common_tags = set(ei.tags) & set(ej.tags)
            if common_tags:
                add_edge(ei.id, ej.id, min(len(common_tags) * 0.3, 1.0))
            # 同 category
            if ei.category and ei.category == ej.category:
                add_edge(ei.id, ej.id, 0.2)
            # 同 source_file
            sf_i = ei.frontmatter.get("source_file", "")
            sf_j = ej.frontmatter.get("source_file", "")
            if sf_i and sf_i == sf_j and sf_i != "initial_migration":
                add_edge(ei.id, ej.id, 0.15)

    # related_entries 显式关联
    for entry in all_entries:
        for ref_id in entry.frontmatter.get("related_entries", []):
            if any(e.id == ref_id for e in all_entries):
                add_edge(entry.id, ref_id, 0.8)

    edges = [{"source": s, "target": t, "weight": round(w, 2)} for (s, t), w in edge_set.items()]

    # 计算每个节点的度数
    degree: dict[str, int] = {n_["id"]: 0 for n_ in nodes}
    for e in edges:
        degree[e["source"]] = degree.get(e["source"], 0) + 1
        degree[e["target"]] = degree.get(e["target"], 0) + 1
    for node in nodes:
        node["degree"] = degree.get(node["id"], 0)

    return {"nodes": nodes, "edges": edges}


@router.post("/knowledge/wiki/backfill-images")
async def backfill_wiki_images(request: Request):
    """为现有 wiki 词条补录关联图片引用。"""
    wiki_mgr = _get_wiki_manager(request)
    result = wiki_mgr.backfill_images()
    return result
