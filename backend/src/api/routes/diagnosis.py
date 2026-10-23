"""运行诊断 API — 数据集 / 分析任务 / 结果曲线 / 事件告警 / 异动根因 LLM 分析（PRD v2.0 四）。

异动根因分析复用本系统专家规则（expert_rules_data）与技术知识库（wiki 检索），
LLM 走模型管理场景路由（root_cause），按事件窗组织数据摘要，结果缓存随分析结果。
"""

import json
import os
import re
import time

import numpy as np
import pandas as pd
from fastapi import APIRouter, HTTPException, Request, UploadFile, File
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from sqlalchemy import func

from src.diagnosis import service
from src.diagnosis.service import (DEMO_DATA_DIR, UPLOAD_DIR, jobs, results,
                                   run_pipeline, series_payload, build_summary,
                                   categorized_events)

router = APIRouter()

UPLOAD_SUFFIXES = {".xlsx"}


# ---------------------------------------------------------------- 数据集
def _list_dir(d: str, kind: str):
    out = []
    if not os.path.isdir(d):
        return out
    for f in sorted(os.listdir(d)):
        if os.path.splitext(f)[1].lower() in UPLOAD_SUFFIXES and not f.startswith("~$"):
            out.append({"name": f, "kind": kind,
                        "size_mb": round(os.path.getsize(os.path.join(d, f)) / 1048576, 1)})
    return out


@router.get("/datasets")
async def list_datasets():
    return {"datasets": _list_dir(DEMO_DATA_DIR, "demo") + _list_dir(UPLOAD_DIR, "upload")}


@router.post("/datasets/upload")
async def upload_dataset(file: UploadFile = File(...)):
    if not file.filename or os.path.splitext(file.filename)[1].lower() not in UPLOAD_SUFFIXES:
        raise HTTPException(400, "仅支持 .xlsx 数据集")
    dest = os.path.join(UPLOAD_DIR, os.path.basename(file.filename))
    with open(dest, "wb") as f:
        f.write(await file.read())
    return {"success": True, "name": os.path.basename(file.filename)}


@router.delete("/datasets/{name}")
async def delete_dataset(name: str):
    """仅允许删除上传目录的数据集（演示数据内置只读）。"""
    import glob as _glob
    for d in (UPLOAD_DIR,):
        for p in _glob.glob(os.path.join(d, "*")):
            if os.path.basename(p) == name:
                os.remove(p)
                return {"success": True}
    raise HTTPException(404, "数据集不存在或为内置演示数据（不可删除）")


def _resolve_dataset(name: str) -> str:
    for d in (UPLOAD_DIR, DEMO_DATA_DIR):
        p = os.path.join(d, name)
        if os.path.exists(p):
            return p
    raise HTTPException(404, f"数据集 {name} 不存在")


# ---------------------------------------------------------------- 算法选择（模型管理-算法模型联动）
def _load_model_config(mid: str) -> dict:
    """轻量读取算法配置 json（不加载权重）。"""
    cfg_path = os.path.join(os.path.dirname(service.__file__), "models", mid, f"{mid}.json")
    if not os.path.exists(cfg_path):
        raise HTTPException(404, f"算法 {mid} 不存在")
    with open(cfg_path, "r", encoding="utf-8") as f:
        return json.load(f)


@router.get("/models")
async def list_models():
    """运行诊断可用算法：本地 models/ 目录 ∩ 模型管理注册表（取启用的）。"""
    from src.services import model_registry_service
    import re as _re

    root = os.path.join(os.path.dirname(service.__file__), "models")
    mids = sorted(d for d in os.listdir(root)
                  if os.path.isdir(os.path.join(root, d)) and not d.startswith("__")
                  and os.path.exists(os.path.join(root, d, f"{d}.json")))

    # 注册表条目 → mid（从 file_path 提取 models/<mid>/）
    reg_by_mid = {}
    for m in model_registry_service.list_models()["models"]:
        mm = _re.search(r"models[\\/](.+?)[\\/]", m.get("file_path") or "")
        if mm:
            reg_by_mid[mm.group(1)] = m

    out = []
    for mid in mids:
        reg = reg_by_mid.get(mid)
        out.append({
            "mid": mid,
            "name": (reg or {}).get("name") or mid,
            "model_type": (reg or {}).get("model_type") or "xgb",
            "type_label": (model_registry_service.TYPE_LABELS.get((reg or {}).get("model_type"))
                           if reg else None) or "XGBoost 残差检测",
            "version": (reg or {}).get("version") or "",
            "status": (reg or {}).get("status") or "enabled",
            "registered": reg is not None,
            "target": (reg or {}).get("target") or "",
            "description": (reg or {}).get("description") or "",
        })
    return {"models": out}


def _realtime_tags(unit_id: str) -> list[dict]:
    """时序库该机组可用标签（key/名称/数据量/时间范围）。"""
    from src.db.engine import get_session
    from src.db.models import TimeSeriesPoint, Parameter
    with get_session() as session:
        name_map = {p.key: p.name for p in session.query(Parameter).all()}
        rows = (session.query(
                    TimeSeriesPoint.parameter_key,
                    func.count(TimeSeriesPoint.id),
                    func.min(TimeSeriesPoint.timestamp),
                    func.max(TimeSeriesPoint.timestamp))
                .filter(TimeSeriesPoint.unit_id == unit_id)
                .group_by(TimeSeriesPoint.parameter_key)
                .order_by(TimeSeriesPoint.parameter_key).all())
    return [{"key": k, "name": name_map.get(k) or k, "points": int(n),
             "first": str(t0), "last": str(t1)} for k, n, t0, t1 in rows]


def _norm(s: str) -> str:
    return re.sub(r"[\s_\-·．.（）()：:]", "", str(s)).lower()


def _auto_match(model_name: str, tags: list[dict]) -> dict | None:
    """算法测点中文名 → 实时标签自动匹配：规范名相等，或去 _value 等后缀后相等。"""
    suffix = re.compile(r"_(value|referValue|coalLossValue|optimalLossValue)$")
    by_norm: dict[str, dict] = {}
    for t in tags:
        base = suffix.sub("", t["key"])
        for cand in {t["key"], base, t["name"]}:
            by_norm.setdefault(_norm(cand), t)
    for cand in (model_name, suffix.sub("", _norm(model_name))):
        hit = by_norm.get(_norm(cand)) or by_norm.get(cand)
        if hit:
            return {"key": hit["key"], "name": hit["name"], "points": hit["points"]}
    return None


@router.get("/models/{mid}/fields")
async def model_fields(mid: str, unit_id: str = "GT-01"):
    """算法所需字段清单 + 实时标签自动匹配（数据-算法匹配关系的事实源）。"""
    cfg = _load_model_config(mid)
    measure = cfg.get("measure_points") or {}
    if not measure:
        raise HTTPException(422, f"算法 {mid} 配置缺少 measure_points，无法获取字段清单")
    # 同名多后缀时 _value（原始值）优先于 _referValue/_coalLossValue 等派生值
    tags = sorted(_realtime_tags(unit_id),
                  key=lambda t: (0 if t["key"].endswith("_value") else 1, t["key"]))
    required = []
    for tag, name in measure.items():
        required.append({"tag": tag, "name": name, "match": _auto_match(name, tags)})
    return {"model_id": mid, "unit_id": unit_id,
            "required": required, "realtime_tags": tags}


# ---------------------------------------------------------------- 分析任务
class AnalyzeRequest(BaseModel):
    mode: str = "dataset"                  # dataset | realtime
    file_name: str = ""                    # dataset 模式：数据集名
    model_id: str = ""                     # 指定算法 mid；空则自动检测
    unit_id: str = "GT-01"                 # realtime 模式
    start: str = ""
    end: str = ""
    tag_mapping: dict = {}                 # realtime 模式：算法 tag → 实时 parameter_key


REALTIME_MAX_ROWS = 500_000


def _fetch_realtime_df(unit_id: str, start: str, end: str, tag_mapping: dict, required: set) -> pd.DataFrame:
    """实时库取数 → 透视成 clean_df 同构（date + 算法 tag 列）。"""
    from src.db.engine import get_session
    from src.db.models import TimeSeriesPoint

    inv = {v: k for k, v in tag_mapping.items()}
    if len(inv) != len(tag_mapping):
        dup = {v for v in tag_mapping.values() if list(tag_mapping.values()).count(v) > 1}
        raise ValueError(f"多个算法字段映射到了同一实时标签: {', '.join(sorted(dup)[:3])}")
    keys = list(inv.keys())
    with get_session() as session:
        rows = (session.query(TimeSeriesPoint.timestamp, TimeSeriesPoint.parameter_key,
                              TimeSeriesPoint.value)
                .filter(TimeSeriesPoint.unit_id == unit_id,
                        TimeSeriesPoint.parameter_key.in_(keys),
                        TimeSeriesPoint.timestamp >= pd.to_datetime(start),
                        TimeSeriesPoint.timestamp <= pd.to_datetime(end))
                .order_by(TimeSeriesPoint.timestamp).all())
    if not rows:
        raise ValueError("所选时间范围内没有映射标签的数据，请检查时间范围与字段匹配")

    df = pd.DataFrame(rows, columns=["date", "key", "value"])
    df["key"] = df["key"].map(inv)
    wide = df.pivot_table(index="date", columns="key", values="value", aggfunc="mean")
    wide = wide.reset_index()
    for c in wide.columns:
        if c != "date":
            wide[c] = pd.to_numeric(wide[c], errors="coerce")
    wide = (wide.dropna(axis=1, how="all")
                .sort_values("date").drop_duplicates(subset=["date"]).reset_index(drop=True))
    if len(wide) > REALTIME_MAX_ROWS:
        raise ValueError(f"实时数据量过大（{len(wide)} 行 > {REALTIME_MAX_ROWS}），请缩小时间范围")
    missing_cols = [t for t in required if t not in wide.columns]
    if missing_cols:
        raise ValueError(f"映射字段无数据列: {', '.join(missing_cols[:5])}")
    return wide


@router.post("/analyze")
async def analyze(request: Request, req: AnalyzeRequest):
    if req.mode == "realtime":
        if not req.model_id or not req.start or not req.end or not req.tag_mapping:
            raise HTTPException(422, "实时分析需要指定算法、时间范围与字段匹配")
        cfg = _load_model_config(req.model_id)
        required = set((cfg.get("measure_points") or {}).keys())
        unmapped = [t for t in required if not req.tag_mapping.get(t)]
        if unmapped:
            raise HTTPException(422, f"有 {len(unmapped)} 个算法必需字段未匹配实时标签: "
                                     f"{', '.join(unmapped[:5])} ...")
        try:
            wide = _fetch_realtime_df(req.unit_id, req.start, req.end, req.tag_mapping, required)
        except ValueError as e:
            raise HTTPException(422, str(e))

        tmp = os.path.join(UPLOAD_DIR, f"realtime_{int(time.time() * 1000)}.pkl")
        wide.to_pickle(tmp)
        display = f"实时数据 {req.unit_id} {req.start[:16]}~{req.end[:16]} [{req.model_id}]"

        def _runner(path, job):
            try:
                return run_pipeline(path, job, mid=req.model_id)
            finally:
                try:
                    os.remove(path)
                except OSError:
                    pass
        try:
            job_id = jobs.submit(tmp, display, _runner)
        except RuntimeError as e:
            os.remove(tmp)
            raise HTTPException(409, str(e))
        return {"job_id": job_id}

    if not req.file_name:
        raise HTTPException(422, "请选择数据集")
    source = _resolve_dataset(req.file_name)
    if req.model_id:
        _load_model_config(req.model_id)  # 校验算法存在
        runner = lambda p, j: run_pipeline(p, j, mid=req.model_id)  # noqa: E731
    else:
        runner = run_pipeline
    try:
        job_id = jobs.submit(source, req.file_name, runner)
    except RuntimeError as e:
        raise HTTPException(409, str(e))
    return {"job_id": job_id}


@router.get("/jobs/{job_id}")
async def job_status(job_id: str):
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(404, "任务不存在")
    return job.to_dict()


@router.get("/latest")
async def latest_result():
    """最近一次分析结果 summary（页面刷新恢复）。"""
    r = results.latest()
    if r is None:
        return {"summary": None}
    return {"summary": build_summary(r)}


@router.get("/results/{result_id}/summary")
async def result_summary(result_id: str):
    r = results.get(result_id)
    if r is None:
        raise HTTPException(404, "结果不存在或已过期")
    return build_summary(r)


@router.get("/results/{result_id}/series")
async def result_series(result_id: str, tag: str):
    r = results.get(result_id)
    if r is None:
        raise HTTPException(404, "结果不存在或已过期")
    try:
        return series_payload(r, tag)
    except ValueError as e:
        raise HTTPException(404, str(e))


# ---------------------------------------------------------------- 异动根因分析（LLM 综合判断）
def _core_keywords(tag_name: str) -> list:
    """告警测点中文名 → 检索核心词（去数字/序号）。"""
    words = []
    if "分散度" in tag_name:
        words += ["排气温度", "分散度", "燃烧"]
    elif "排气温度" in tag_name:
        words += ["排气温度", "燃烧"]
    if "振动" in tag_name or "振幅" in tag_name:
        words += ["振动", "燃烧"]
    if "压气机" in tag_name:
        words += ["压气机"]
    if "负荷" in tag_name or "DWATT" in tag_name:
        words += ["负荷"]
    return words or [tag_name]


def _match_expert_rules(alerts: list) -> list:
    """告警测点中文名核心词 ⊆ 规则文本（related_params + condition + conclusion）。"""
    from src.data.expert_rules_data import EXPERT_RULES
    keywords = set()
    for a in alerts:
        keywords.update(_core_keywords(a.get("tag_name", "")))
    hits = []
    for rule in EXPERT_RULES:
        rule_text = " ".join(rule.get("related_params", [])) + rule.get("condition", "") \
            + rule.get("conclusion", "") + rule.get("name", "")
        if any(k in rule_text for k in keywords):
            hits.append({
                "id": rule["id"], "name": rule["name"], "condition": rule["condition"],
                "conclusion": rule["conclusion"], "confidence": rule["confidence"],
                "recommended_actions": rule.get("recommended_actions", ""),
            })
    return hits


def _wiki_excerpts(keywords: set, max_entries: int = 4, max_chars: int = 800) -> list:
    """技术知识库检索摘录（命中去重，每条截断）。"""
    from src.api.main import app  # wiki_manager 挂在 app.state
    wiki = getattr(app.state, "wiki_manager", None)
    if wiki is None:
        return []
    query = " ".join(sorted(keywords))[:60]
    try:
        entries = wiki.search_entries(query, limit=max_entries, use_hybrid=False)
    except Exception:
        return []
    out = []
    for e in entries[:max_entries]:
        content = (e.get("content") or "")[:max_chars]
        out.append({"title": e.get("title", ""), "id": e.get("id", ""), "excerpt": content})
    return out


def _data_digest(result) -> str:
    """数据摘要（按事件窗组织）：每窗告警 + 全部测点状态 + 代表时刻快照 + 工况参考。"""
    lines = []
    events = categorized_events(result)
    alert_by_id = {a["alert_id"]: a for a in result.alerts}
    for ev in events[:12]:
        lines.append(f"\n### 事件 #{ev['no']} [{ev['label']}] "
                     f"{ev['start'][:16]} ~ {ev['end'][:16]}（负荷同步: {'是' if ev['load_sync'] else '否'}）")
        ev_alerts = [alert_by_id[i] for i in ev["alert_ids"] if i in alert_by_id]
        for a in ev_alerts[:8]:
            m = a.get("metrics", {})
            lines.append(f"- 告警 {a['tag_name']}({a['type_label']}): {a['start_time'][:16]}~{a['end_time'][:16]} "
                         f"最大残差 {m.get('max_abs_res', '-')} 持续 {a['duration_min']}min")
        # 窗内全部测点状态（正常测点是"S3 正常"等判据的证据前提）
        ws = pd.Timestamp(ev["start"]).to_datetime64()
        we = pd.Timestamp(ev["end"]).to_datetime64()
        abnormal, normal = [], []
        for t in result.tags_meta:
            if t.get("ref"):
                continue
            seg = result.series.get(t["tag"])
            if seg is None or seg.pred is None:
                continue
            m = (seg.dates >= ws) & (seg.dates <= we)
            n_abn = int(seg.anomaly[m].sum())
            (abnormal if n_abn > 0 else normal).append(f"{t['name']}({n_abn})")
        lines.append(f"- 窗内异常测点: {'、'.join(abnormal[:12]) if abnormal else '无'}")
        lines.append(f"- 窗内正常测点（判据前提）: {'、'.join(normal[:12])}{' 等' if len(normal) > 12 else ''}")
        # 代表时刻快照（窗中点，含工况参考）
        mid = ws + (we - ws) // 2
        snap = []
        for tag in list(result.series.keys())[:20]:
            seg = result.series[tag]
            v = service.value_at(seg, mid)
            if v is None:
                continue
            val, abn = v
            snap.append(f"{seg.name}={round(val, 1)}{'*' if abn else ''}")
        if snap:
            lines.append(f"- 窗中点同时刻快照（* 为异常）: {'、'.join(snap)}")
    if len(events) > 12:
        lines.append(f"\n（其余 {len(events) - 12} 个事件略）")
    return "\n".join(lines)


class LlmAnalysisRequest(BaseModel):
    focus_tags: list = []


async def _run_llm_analysis(result, focus_tags: list) -> dict:
    cache_key = "llm:" + ",".join(sorted(focus_tags))
    if cache_key in result.llm_cache:
        return result.llm_cache[cache_key]

    t0 = time.time()
    # ① 规则匹配（确定性）
    scoped = result.alerts
    if focus_tags:
        scoped = [a for a in result.alerts if a["tag"] in focus_tags] or result.alerts
    rules_hit = _match_expert_rules(scoped)
    keywords = set()
    for a in scoped:
        keywords.update(_core_keywords(a.get("tag_name", "")))

    # ② 知识库摘录
    wiki_hits = _wiki_excerpts(keywords)

    # ③ 数据摘要（按事件窗）
    digest = _data_digest(result)

    # ④ LLM 综合判断（模型管理 root_cause 场景路由；失败降级规则兜底）
    rules_text = "\n".join(
        f"- {r['id']} {r['name']}（置信度 {r['confidence']}）：{r['condition']} → {r['conclusion']}\n  处理建议: {r['recommended_actions']}"
        for r in rules_hit) or "（无命中规则）"
    wiki_text = "\n".join(f"- 《{w['title']}》（词条 {w['id']}）: {w['excerpt']}" for w in wiki_hits) or "（知识库无相关词条）"

    system_prompt = (
        "你是燃气轮机运行诊断专家。基于给定的专家规则命中、技术知识库摘录和按事件窗组织的"
        "监测数据摘要，做跨测点综合根因分析。要求：\n"
        "1. 组合判据交叉核对（同一时间窗/同一时刻的测点状态对照，注意利用正常测点作为排除证据）；\n"
        "2. 输出根因假设排序（每条含：支持证据、排除证据、置信度、验证方法）；\n"
        "3. 给出处理建议，逐条标注来源（依据规则 id 或《词条名》）；\n"
        "4. 用 Markdown 输出，结构：## 结论摘要 / ## 根因假设 / ## 处理建议 / ## 证据附录。")

    user_msg = (f"## 命中的专家规则\n{rules_text}\n\n## 技术知识库摘录\n{wiki_text}\n\n"
                f"## 监测数据摘要（按事件窗）\n{digest}")

    llm_source, llm_answer = "llm", None
    try:
        from src.services.llm_factory import create_chat_model
        from langchain_core.messages import SystemMessage, HumanMessage
        llm = create_chat_model("root_cause", timeout=300)
        resp = await llm.ainvoke([SystemMessage(content=system_prompt),
                                  HumanMessage(content=user_msg)])
        llm_answer = resp.content
        if not str(llm_answer).strip():
            raise ValueError("LLM 空回复")
    except Exception as e:
        llm_source = "fallback"
        llm_answer = (f"## 结论摘要\n\nLLM 服务不可用（{e}），以下为规则库兜底结果：\n\n"
                      f"## 命中专家规则\n{rules_text}\n\n## 监测数据摘要\n{digest}")

    out = {
        "source": llm_source,
        "rules_hit": rules_hit,
        "wiki_entries": wiki_hits,
        "events": categorized_events(result),
        "answer": str(llm_answer),
        "elapsed_ms": int((time.time() - t0) * 1000),
    }
    result.llm_cache[cache_key] = out
    return out


@router.post("/results/{result_id}/llm-analysis")
async def llm_analysis(request: Request, result_id: str, req: LlmAnalysisRequest):
    r = results.get(result_id)
    if r is None:
        raise HTTPException(404, "结果不存在或已过期")
    return await _run_llm_analysis(r, req.focus_tags)


@router.get("/results/{result_id}/report")
async def download_report(result_id: str):
    """Markdown 分析报告下载（综合根因结果 + 事件分类 + 告警表）。"""
    r = results.get(result_id)
    if r is None:
        raise HTTPException(404, "结果不存在或已过期")
    summary = build_summary(r)
    llm = r.llm_cache.get("llm:") or (await _run_llm_analysis(r, []))

    lines = [f"# 燃机异动检测综合分析报告",
             f"",
             f"- 数据集: {r.file_name}  |  模型: {r.mid}",
             f"- 数据范围: {r.date_range[0]} ~ {r.date_range[1]}（{r.rows} 行）",
             f"- 生成时间: {time.strftime('%Y-%m-%d %H:%M:%S')}",
             f"- 告警总数: {summary['alert_total']}（模型 {summary['alert_total'] - sum(summary['business'].values())}"
             f" / 业务 {sum(summary['business'].values())}）",
             "",
             "## 事件分类",
             ""]
    for ev in summary["events"]:
        lines.append(f"- #{ev['no']} [{ev['label']}] {ev['start'][:16]} ~ {ev['end'][:16]}"
                     f"（负荷同步: {'是' if ev['load_sync'] else '否'}）")
    lines += ["", "## 综合根因分析", "",
              f"> 分析来源: {'LLM（' + '规则+知识库+数据摘要）' if llm['source'] == 'llm' else '规则库兜底（LLM 不可用）'}",
              "", str(llm["answer"]), "", "## 告警明细", "",
              "| 测点 | 类型 | 起止 | 持续(min) | 最大残差 | 级别 |",
              "|---|---|---|---|---|---|"]
    for a in summary["alerts"]:
        lines.append(f"| {a['tag_name']} | {a['type_label']} | {a['start_time'][:16]}~{a['end_time'][:16]} "
                     f"| {a['duration_min']} | {a.get('metrics', {}).get('max_abs_res', '-')} | {a['severity']} |")
    return PlainTextResponse("\n".join(lines), media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition":
                                      f"attachment; filename=diagnosis_report_{result_id}.md"})
