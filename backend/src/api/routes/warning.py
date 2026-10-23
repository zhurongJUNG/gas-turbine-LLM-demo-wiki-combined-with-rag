"""预警管理 API — 预警列表、预警详情、统一告警中心。"""

from datetime import datetime
import random
from fastapi import APIRouter

router = APIRouter()

# Mock 预警数据
MOCK_WARNINGS = [
    {"id": "W001", "level": "高", "source": "预警诊断模型", "message": "排气温度超限", "parameter": "排气温度", "value": 585.2, "threshold": 580.0, "unit": "°C", "time": "2026-05-10 08:32:15", "status": "active"},
    {"id": "W002", "level": "中", "source": "预警诊断模型", "message": "压气机效率下降趋势", "parameter": "压气机效率", "value": 86.2, "threshold": 88.0, "unit": "%", "time": "2026-05-10 07:15:42", "status": "active"},
    {"id": "W003", "level": "低", "source": "能效分析模型", "message": "热耗率偏差增大", "parameter": "热耗率", "value": 8450, "threshold": 8200, "unit": "kJ/kWh", "time": "2026-05-10 06:00:00", "status": "active"},
    {"id": "W004", "level": "中", "source": "振动监测", "message": "透平轴向振动偏高", "parameter": "振动_轴向", "value": 5.8, "threshold": 5.0, "unit": "mm/s", "time": "2026-05-09 22:10:33", "status": "resolved"},
    {"id": "W005", "level": "高", "source": "预警诊断模型", "message": "燃烧器喷嘴压差异常", "parameter": "燃烧器压差", "value": 2.1, "threshold": 1.8, "unit": "kPa", "time": "2026-05-09 18:45:20", "status": "resolved"},
]


@router.get("/list")
async def get_warnings(status: str = None):
    """获取预警列表。"""
    warnings = MOCK_WARNINGS
    if status:
        warnings = [w for w in warnings if w["status"] == status]
    return {"warnings": warnings, "total": len(warnings)}


# ================================================================
# 统一告警中心 — 跨模块告警聚合（PRD v2.0 平台能力）
#
# 来源注册表：各业务模块注册 loader 即接入；未实现的模块 loader=None
# （条目为空、available=False），功能上线后补充 loader 即可纳管。
# ================================================================

_LEVEL_MAP = {"高": "high", "中": "medium", "低": "low"}
_SOURCE_DEFS = [
    # (key, label, category, link, loader)
    ("monitor", "在线监测", "阈值告警", "/monitor/global", "_load_monitor"),
    ("energy", "能效智能分析", "能效分析告警", "/energy/realtime", "_load_energy"),
    ("diagnosis", "运行诊断", "异动检测告警", "/diagnosis/warning", "_load_diagnosis"),
    ("health", "健康评估", "健康评估告警", "/health", None),          # 预留
    ("dispatch", "调度管理", "单据传输异常", "/schedule", None),      # 预留
]


def _mk(key: str, label: str, category: str, link: str, *, id_: str, title: str,
        level: str, time_: str, detail: str = "", target: str = "",
        status: str = "active") -> dict:
    return {"id": f"{key}-{id_}", "source": key, "source_label": label,
            "category": category, "title": title, "detail": detail,
            "level": _LEVEL_MAP.get(level, "medium"), "time": time_,
            "status": status, "target": target, "link": link}


def _load_monitor() -> list[dict]:
    """在线监测：实时参数阈值告警（实时数据引擎 warnings）+ 监测类预警。"""
    key, label, category, link, _ = _SOURCE_DEFS[0]
    items = []
    try:
        from src.data.connector import get_realtime_data
        rt = get_realtime_data()
        ts = rt.get("timestamp") or datetime.now().isoformat(timespec="seconds")
        for i, w in enumerate(rt.get("warnings") or []):
            items.append(_mk(key, label, category, link, id_=f"rt{i}",
                             title=str(w), level="中", time_=str(ts),
                             detail="实时监测参数超出阈值区间"))
    except Exception:
        pass
    for w in MOCK_WARNINGS:
        if w["status"] == "active" and w["source"] in ("预警诊断模型", "振动监测"):
            items.append(_mk(key, label, category, link, id_=w["id"],
                             title=w["message"], level=w["level"], time_=w["time"],
                             detail=f"{w['parameter']} 当前 {w['value']}{w['unit']}，阈值 {w['threshold']}{w['unit']}",
                             target=w["parameter"]))
    return items


def _load_energy() -> list[dict]:
    """能效智能分析：能效模型类告警。"""
    key, label, category, link, _ = _SOURCE_DEFS[1]
    return [_mk(key, label, category, link, id_=w["id"], title=w["message"],
                level=w["level"], time_=w["time"], status=w["status"],
                detail=f"{w['parameter']} 当前 {w['value']}{w['unit']}，基准 {w['threshold']}{w['unit']}",
                target=w["parameter"])
            for w in MOCK_WARNINGS if w["source"] == "能效分析模型"]


def _load_diagnosis() -> list[dict]:
    """运行诊断：最近一次异动检测的模型/业务告警（内存 ResultStore）。"""
    key, label, category, link, _ = _SOURCE_DEFS[2]
    try:
        from src.diagnosis.service import results
        r = results.latest()
        if r is None:
            return []
        sev_map = {"critical": "高", "warning": "中"}
        return [_mk(key, label, category, link, id_=a["alert_id"],
                    title=f"{a['tag_name']} {a['type_label']}",
                    level=sev_map.get(a.get("severity"), "中"),
                    time_=a["start_time"], target=a.get("tag_name", ""),
                    detail=f"{a['start_time'][:16]}~{a['end_time'][:16]} "
                           f"持续 {a['duration_min']}min，"
                           f"最大残差 {a.get('metrics', {}).get('max_abs_res', '-')}")
                for a in sorted(r.alerts, key=lambda x: x["start_time"], reverse=True)]
    except Exception:
        return []


@router.get("/center")
def warning_center():
    """统一告警中心：跨模块告警聚合（未实现来源预留）。"""
    import time as _time

    by_source, items = [], []
    for key, label, category, link, loader_name in _SOURCE_DEFS:
        if loader_name is None:
            by_source.append({"key": key, "label": label, "category": category,
                              "count": 0, "available": False})
            continue
        try:
            loaded = globals()[loader_name]()
        except Exception:
            loaded = []
        items.extend(loaded)
        by_source.append({"key": key, "label": label, "category": category,
                          "count": len(loaded), "available": True})

    items.sort(key=lambda x: x["time"], reverse=True)
    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "total": len(items),
        "active_total": sum(1 for i in items if i["status"] == "active"),
        "by_source": by_source,
        "items": items[:200],
        "server_now": _time.time(),
    }


@router.get("/{warning_id}")
async def get_warning_detail(warning_id: str):
    """获取预警详情。"""
    warning = next((w for w in MOCK_WARNINGS if w["id"] == warning_id), None)
    if warning is None:
        return {"error": "预警不存在"}
    return {
        **warning,
        "suggestions": [
            "检查燃烧器状态和燃气品质",
            "对比历史同工况参数趋势",
            "关注关联参数变化（振动、温度场）",
        ],
        "history": [
            {"time": "2026-05-08 10:00:00", "value": 575.1, "status": "正常"},
            {"time": "2026-05-09 10:00:00", "value": 579.8, "status": "临界"},
            {"time": "2026-05-10 08:00:00", "value": 585.2, "status": "超限"},
        ],
    }
