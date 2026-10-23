"""运行诊断推理服务 — 源项目 demo_app/inference.py 移植（PRD v2.0 四.0/4.1）。

链路：数据装载 → 工况标注 → 35 测点 XGB 推理 → 业务告警 → 告警段提取
     → 事件窗切分（分散度组合状态机）→ 事件分类（六类）→ 结果缓存。

口径与源项目一致：
- 异常点：分位区间外 且 |实际值 − 预测值| > RESIDUAL_THRESHOLD（统一绝对阈值 4）
- 告警段：连续 run 提取（间隔 ≤5 采样点并段，段长 ≥3 成告警）
- 事件窗：状态 = 活跃告警的分散度组合（S1/S2/S3 子集），组合变化即新窗，
  空档 ≤15 分钟视为延续；「随负荷同步增长」由窗内 ≥2 个异常分散度与 DWATT
  的 Pearson r≥0.6 判定（时间最近邻对齐）

线程模型：ThreadPoolExecutor(max_workers=1) 串行（data_processor.clean_df 共享状态）。
"""

import hashlib
import os
import re
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

# ---------------------------------------------------------------- 常量（源 demo_app/settings.py）
RESIDUAL_THRESHOLD = 4      # 统一绝对残差阈值
SEG_MIN_LEN = 3             # 段最短样本数
SEG_GAP = 5                 # 相邻异常间隔 <=5 个样本并段
SERIES_MAX_POINTS = 20000   # 单测点下发前端的最大点数
RESULT_CACHE_MAX = 5        # 内存保留的分析结果份数（LRU）
PHASE = "stable"            # 参与建模/推理的工况

# 模型注册表：按数据列名前缀路由
MODELS = {"hd1_97": {"tag_prefix": "R1MK6:G1_"}}
DEFAULT_MID = "hd1_97"

# 工况参考测点（无模型预测，仅原始曲线 + LLM 判据上下文）
REFERENCE_TAGS = [
    "R1MK6:G1_CPD",        # 压气机排气压力
    "R1MK6:G1_atid10",     # 环境温度
    "R1MK6:S1_TNH_RPM",    # 机组转速
    "R1MK6:G1.CSGV",       # IGV开度
    "R1MK6:G1_afpcs",      # 大气压力
    "R1MK6:G1.DWATT",      # 机组负荷
    "R1MK6E:G1.A_96KP08_A2",  # 8号燃烧室筒-中频段峰值振幅
]
REFERENCE_TAG_NAMES = {
    "R1MK6E:G1.A_96KP08_A2": "8号燃烧室筒-中频段(Medium)-峰值振幅",
}

# 运行目录（backend/data/diagnosis/，宿主 bind mount 持久化）
_DATA_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data", "diagnosis"))
DEMO_DATA_DIR = os.path.join(_DATA_ROOT, "demo_data")
UPLOAD_DIR = os.path.join(_DATA_ROOT, "uploads")
REPORT_DIR = os.path.join(_DATA_ROOT, "reports")
for _d in (DEMO_DATA_DIR, UPLOAD_DIR, REPORT_DIR):
    os.makedirs(_d, exist_ok=True)


# ---------------------------------------------------------------- 模型单例
_model_cache: dict = {}


def get_model(mid: str = DEFAULT_MID):
    """懒加载模型（串行推理线程内调用，天然无并发）。"""
    if mid not in _model_cache:
        from src.diagnosis.core.base_model import BaseModel
        from src.diagnosis.core.config_loader import model_dir

        class _M(BaseModel):
            pass

        _model_cache[mid] = _M(train_mode=False, model_dir=model_dir(mid))
    return _model_cache[mid]


# ---------------------------------------------------------------- 数据结构
@dataclass
class TagSeries:
    tag: str
    name: str
    dates: np.ndarray
    actual: np.ndarray
    pred: np.ndarray
    lower: np.ndarray
    upper: np.ndarray
    anomaly: np.ndarray
    residual: np.ndarray


@dataclass
class Alert:
    alert_id: str
    type: str                  # model | control_limit | sensor_limit | dead_point
    type_label: str
    tag: str
    tag_name: str
    start_idx: int = -1
    end_idx: int = -1
    start_time: str = ""
    end_time: str = ""
    duration_min: float = 0.0
    n_samples: int = 0
    severity: str = "warning"
    metrics: dict = field(default_factory=dict)
    detail: dict = field(default_factory=dict)
    related_alert_ids: list = field(default_factory=list)

    def to_dict(self):
        return dict(self.__dict__)


@dataclass
class AnalysisResult:
    result_id: str
    file_name: str
    rows: int
    date_range: list
    phase_counts: dict
    dates_all: list
    tags_meta: list
    alerts: list
    business_raw: dict
    mid: str = ""
    series: dict = field(default_factory=dict)
    win_size: int = 10
    llm_cache: dict = field(default_factory=dict)


class Job:
    def __init__(self, job_id: str, file_name: str):
        self.job_id = job_id
        self.file_name = file_name
        self.status = "queued"
        self.stage = ""
        self.progress = 0
        self.result_id = None
        self.error = None
        self.created = time.time()

    def to_dict(self):
        return {"job_id": self.job_id, "file_name": self.file_name, "status": self.status,
                "stage": self.stage, "progress": self.progress,
                "result_id": self.result_id, "error": self.error}


class ResultStore:
    def __init__(self, maxsize: int = None):
        self.maxsize = maxsize or RESULT_CACHE_MAX
        self._store: "OrderedDict[str, AnalysisResult]" = OrderedDict()
        self._lock = threading.Lock()

    def put(self, result: AnalysisResult):
        with self._lock:
            self._store[result.result_id] = result
            self._store.move_to_end(result.result_id)
            while len(self._store) > self.maxsize:
                self._store.popitem(last=False)

    def get(self, result_id: str):
        with self._lock:
            r = self._store.get(result_id)
            if r is not None:
                self._store.move_to_end(result_id)
            return r

    def latest(self):
        with self._lock:
            return next(reversed(self._store.values()), None)


results = ResultStore()


class JobStore:
    """串行任务队列：同一时刻仅一个运行中 job（保护共享 clean_df 状态）。"""

    def __init__(self):
        self._executor = ThreadPoolExecutor(max_workers=1)
        self.jobs: "OrderedDict[str, Job]" = OrderedDict()
        self._lock = threading.Lock()

    def submit(self, source_path: str, file_name: str, runner) -> str:
        with self._lock:
            running = [j for j in self.jobs.values() if j.status in ("queued", "running")]
            if running:
                raise RuntimeError("已有分析任务在运行，请等待完成后再发起（当前仅支持串行分析）")
            job_id = hashlib.md5(f"{source_path}{time.time()}".encode()).hexdigest()[:8]
            job = Job(job_id, file_name)
            self.jobs[job_id] = job
            if len(self.jobs) > 20:
                for k in [k for k, v in self.jobs.items() if v.status in ("done", "error")][:5]:
                    self.jobs.pop(k, None)
        self._executor.submit(self._run, job, source_path, runner)
        return job_id

    @staticmethod
    def _run(job: Job, source_path: str, runner):
        job.status = "running"
        try:
            result = runner(source_path, job)
            job.result_id = result.result_id
            job.status = "done"
            job.progress = 100
            job.stage = "done"
        except Exception as exc:
            import traceback
            traceback.print_exc()
            job.status = "error"
            job.error = str(exc)

    def get(self, job_id: str) -> Job:
        return self.jobs.get(job_id)

    def latest_running(self):
        return next((j for j in self.jobs.values() if j.status in ("queued", "running")), None)


jobs = JobStore()


# ---------------------------------------------------------------- 主流水线
def detect_mid(columns) -> str:
    cols = [str(c) for c in columns]
    for mid, info in MODELS.items():
        if any(c.startswith(info["tag_prefix"]) for c in cols):
            return mid
    return DEFAULT_MID


def _load_clean(source_path: str, model):
    dp = model.data_processor
    dp.load_data(file_path=str(source_path))
    if not str(source_path).lower().endswith('.pkl'):
        dp.process_data()  # xlsx 走完整解析；pkl 已直接装载 clean_df
    return dp.clean_df


def run_pipeline(source_path: str, job: Job, _get_model=get_model, mid: str = "") -> AnalysisResult:
    """mid 为空时按数据列前缀自动检测；指定时直接使用该算法。"""
    t0 = time.time()
    job.stage, job.progress = "load", 5

    model = _get_model(mid or DEFAULT_MID)
    clean_df = _load_clean(source_path, model)
    if not mid:
        mid = detect_mid(clean_df.columns)
        if mid != DEFAULT_MID:
            model = _get_model(mid)
            clean_df = _load_clean(source_path, model)

    if "date" not in clean_df.columns:
        raise ValueError("数据缺少 date 时间列，无法分析")
    required = set(model.all_point_dict.keys())
    missing = [t for t in required if t not in clean_df.columns]
    if missing:
        raise ValueError(f"数据缺少模型 {mid} 必需测点（共 {len(missing)} 个）: {', '.join(missing[:5])} ...")

    job.stage, job.progress = "split", 10
    if "phase" not in clean_df.columns:
        model.data_processor.split_train_data(
            det_win_size=model.win_size,
            operating_det=model.phase_detector,
            data_type_dict=model.phase_types_dict)
        clean_df = model.data_processor.clean_df

    job.stage, job.progress = "infer", 15
    series_map = infer_all_tags(clean_df, model, job)
    build_reference_series(clean_df, model, series_map)

    job.stage, job.progress = "post", 90
    biz_raw = business_alerts(clean_df, model)
    alerts = build_alerts(clean_df, model, series_map, biz_raw)
    link_related(alerts)

    result_id = hashlib.md5(f"{source_path}{time.time()}".encode()).hexdigest()[:8]
    result = AnalysisResult(
        result_id=result_id,
        file_name=job.file_name,
        mid=mid,
        rows=int(len(clean_df)),
        date_range=[str(clean_df["date"].iloc[0]), str(clean_df["date"].iloc[-1])],
        phase_counts={str(k): int(v) for k, v in
                      clean_df["phase"].value_counts().to_dict().items()},
        dates_all=[d.strftime("%Y-%m-%d %H:%M:%S") for d in clean_df["date"]],
        tags_meta=build_tags_meta(model, series_map, alerts),
        alerts=alerts,
        business_raw=biz_raw,
        series=series_map,
        win_size=model.win_size,
    )
    print(f"[diagnosis] 分析完成 {job.file_name}: {len(clean_df)} 行, "
          f"{len(alerts)} 条告警, 耗时 {time.time() - t0:.1f}s")
    results.put(result)
    return result


def infer_all_tags(clean_df: pd.DataFrame, model, job) -> dict:
    out = {}
    tags = model.ker_point_tags
    for i, k in enumerate(tags):
        job.stage = f"infer({i + 1}/{len(tags)})"
        job.progress = 15 + int(70 * (i + 1) / len(tags))
        fea_cols = model.points_for_model[PHASE][k]
        X, y, idx = model.extract_sliding_window_features(
            df=clean_df, target_col=k, feature_cols=fea_cols,
            win_size=model.win_size, phase_str=PHASE)
        if X.shape[0] == 0:
            continue
        preds, labels, _ = model.ts_detector.predict_sample(
            model.model_dict[PHASE][k]["detectors"], X, y)
        lower = preds[1] if len(preds) > 1 and len(preds[1]) else None
        upper = preds[2] if len(preds) > 2 and len(preds[2]) else None
        actual = np.asarray(y, dtype=float)
        pred = np.asarray(preds[0], dtype=float)
        residual = actual - pred
        lo = np.asarray(lower, dtype=float) if lower is not None else None
        up = np.asarray(upper, dtype=float) if upper is not None else None
        out_of_band = np.ones(len(y), dtype=bool)
        if lo is not None and up is not None:
            out_of_band = (actual < lo) | (actual > up)
        anomaly = (out_of_band & (np.abs(residual) > RESIDUAL_THRESHOLD)).astype(int)
        out[k] = TagSeries(
            tag=k, name=model.all_point_dict.get(k, k),
            dates=clean_df["date"].values[idx],
            actual=actual, pred=pred, lower=lo, upper=up,
            anomaly=anomaly, residual=residual)
    if not out:
        raise ValueError("当前数据没有稳态（stable）工况样本，无法进行模型推理。"
                         "稳态判据为机组负荷 DWATT > 250，请检查数据工况。")
    return out


def build_reference_series(clean_df: pd.DataFrame, model, series_map: dict):
    pad = model.win_size - 1
    if len(clean_df) <= pad:
        return
    idx = np.arange(pad, len(clean_df))
    dates = clean_df["date"].values[idx]
    for tag in REFERENCE_TAGS:
        if tag not in clean_df.columns or tag in series_map:
            continue
        v = pd.to_numeric(clean_df[tag], errors="coerce").values[idx]
        series_map[tag] = TagSeries(
            tag=tag,
            name=model.all_point_dict.get(tag) or REFERENCE_TAG_NAMES.get(tag, tag),
            dates=dates,
            actual=np.asarray(v, dtype=float),
            pred=None, lower=None, upper=None,
            anomaly=np.zeros(idx.size, dtype=int),
            residual=None)


def business_alerts(clean_df: pd.DataFrame, model) -> dict:
    from src.diagnosis.core.custom_errors import CustomErrorDetector
    det = CustomErrorDetector(dead_points_th=model.config.get("dead_point_th"),
                              all_point_dict=model.all_point_dict)
    return det.abnormal_custom_core(
        current_df=clean_df,
        sensor_point_dict=model.config.get("sensor_error_points") or {},
        control_point_dict=model.config.get("control_system_error_points") or {},
        dead_point_list=model.config.get("dead_points") or [],
        processed_flag=True)


# ---------------------------------------------------------------- 告警段提取
def runs_of(mask: np.ndarray, gap: int = None, min_len: int = None):
    gap = SEG_GAP if gap is None else gap
    min_len = SEG_MIN_LEN if min_len is None else min_len
    idx = np.flatnonzero(mask)
    if idx.size == 0:
        return []
    breaks = np.flatnonzero(np.diff(idx) > gap)
    groups = np.split(idx, breaks + 1)
    return [(int(g[0]), int(g[-1])) for g in groups if len(g) >= min_len]


def seg_metrics(seg: TagSeries, s: int, e: int) -> dict:
    a, p = seg.actual[s:e + 1], seg.pred[s:e + 1]
    err = a - p
    abs_err = np.abs(err)
    rmse = float(np.sqrt(np.mean(err ** 2)))
    mae = float(np.mean(abs_err))
    i_max = int(np.argmax(abs_err))
    metrics = {"rmse": round(rmse, 4), "mae": round(mae, 4),
               "max_abs_res": round(float(abs_err[i_max]), 4),
               "max_res_time": str(pd.Timestamp(seg.dates[s + i_max])),
               "mean_res": round(float(np.mean(err)), 4)}
    mean_abs_actual = float(np.mean(np.abs(a)))
    if mean_abs_actual > 1e-6:
        mape = float(np.mean(abs_err / np.abs(a)))
        metrics["accuracy_pct"] = round(max(0.0, 1 - mape) * 100, 2)
        metrics["accuracy_basis"] = "MAPE"
    else:
        rng = float(np.max(a) - np.min(a)) or 1.0
        metrics["accuracy_pct"] = round(max(0.0, 1 - rmse / rng) * 100, 2)
        metrics["accuracy_basis"] = "NRMSE（测点均值接近 0，MAPE 不适用）"
    return metrics


def _aid(tag: str, key, type_: str) -> str:
    return hashlib.md5(f"{tag}:{key}:{type_}".encode()).hexdigest()[:6]


def build_alerts(clean_df, model, series_map: dict, biz_raw: dict) -> list:
    alerts = []
    # ---- 模型告警段 ----
    for tag, seg in series_map.items():
        if seg.pred is None:
            continue  # 工况参考测点不产生模型告警
        runs = runs_of(seg.anomaly.astype(bool))
        if not runs:
            continue
        outside = seg.anomaly == 0
        baseline = float(np.sqrt(np.mean(seg.residual[outside] ** 2))) if outside.sum() > 10 \
            else float(np.std(seg.residual))
        for s, e in runs:
            m = seg_metrics(seg, s, e)
            sev = "critical" if m["max_abs_res"] > 3 * max(baseline, 1e-9) else "warning"
            alerts.append(Alert(
                alert_id=_aid(tag, s, "model"), type="model", type_label="模型残差异常",
                tag=tag, tag_name=seg.name, start_idx=s, end_idx=e,
                start_time=str(pd.Timestamp(seg.dates[s])),
                end_time=str(pd.Timestamp(seg.dates[e])),
                duration_min=round((pd.Timestamp(seg.dates[e]) - pd.Timestamp(seg.dates[s]))
                                   .total_seconds() / 60, 1),
                n_samples=int(e - s + 1), severity=sev, metrics=m,
                detail={"baseline_rmse": round(baseline, 4)}).to_dict())

    # ---- 业务告警段 ----
    type_map = {"custom1": ("sensor_limit", "超传感器量程", "sensor_error_points"),
                "custom2": ("control_limit", "超控制系统限值", "control_system_error_points"),
                "custom3": ("dead_point", "死点异常", None)}
    dates_ns = clean_df["date"].values
    for key, records in biz_raw.items():
        if key not in type_map or not records:
            continue
        type_, label, cfg_key = type_map[key]
        buckets = {}
        for r in records:
            buckets.setdefault((r["measure_point"], r.get("msg", label)), []).append(r)
        for (tag, msg), items in buckets.items():
            items.sort(key=lambda r: r["time"])
            segs = merge_time_segments(items, dates_ns)
            for t0, t1, items_in in segs:
                detail = {}
                if cfg_key:
                    bounds = (model.config.get(cfg_key) or {}).get(tag)
                    if bounds:
                        lo, hi = float(bounds[0]), float(bounds[1])
                        if lo > -1e5:
                            detail.update({"limit_value": lo, "limit_side": "下限"})
                        elif hi < 1e5:
                            detail.update({"limit_value": hi, "limit_side": "上限"})
                i0 = int(np.searchsorted(dates_ns, pd.Timestamp(t0).to_datetime64()))
                i1 = int(np.searchsorted(dates_ns, pd.Timestamp(t1).to_datetime64(), side="right"))
                if 0 <= i0 < i1 <= len(clean_df) and tag in clean_df.columns:
                    win_vals = clean_df[tag].iloc[i0:i1].dropna().values
                    if win_vals.size:
                        detail["max_value"] = round(float(np.max(win_vals)), 2)
                        detail["min_value"] = round(float(np.min(win_vals)), 2)
                detail["exceed_n"] = len(items_in)
                alerts.append(Alert(
                    alert_id=_aid(tag, t0, type_), type=type_, type_label=label,
                    tag=tag, tag_name=model.all_point_dict.get(tag, tag),
                    start_time=str(t0), end_time=str(t1),
                    duration_min=round((t1 - t0).total_seconds() / 60, 1),
                    n_samples=len(items_in),
                    severity="critical" if type_ in ("control_limit", "sensor_limit") else "warning",
                    detail=detail).to_dict())
    return alerts


def merge_time_segments(items: list, dates_ns: np.ndarray):
    if len(items) == 0:
        return []
    ts = pd.to_datetime([r["time"] for r in items])
    diffs = np.diff(dates_ns.astype("int64"))
    positive = diffs[diffs > 0]
    period = np.median(positive) if positive.size else 60_000_000_000
    max_gap = SEG_GAP * period
    t_int = ts.values.astype("int64")
    breaks = np.flatnonzero(np.diff(t_int) > max_gap)
    groups = np.split(np.arange(len(items)), breaks + 1)
    ok = [g for g in groups if len(g) >= SEG_MIN_LEN]
    if not ok:
        ok = [max(groups, key=len)]  # 全碎片时保留最大组，宁多报不漏报
    return [(ts[g[0]], ts[g[-1]], [items[i] for i in g]) for g in ok]


def link_related(alerts: list):
    n = len(alerts)
    for i in range(n):
        a0, a1 = pd.Timestamp(alerts[i]["start_time"]), pd.Timestamp(alerts[i]["end_time"])
        for j in range(i + 1, n):
            b0, b1 = pd.Timestamp(alerts[j]["start_time"]), pd.Timestamp(alerts[j]["end_time"])
            if a0 <= b1 and b0 <= a1:
                alerts[i]["related_alert_ids"].append(alerts[j]["alert_id"])
                alerts[j]["related_alert_ids"].append(alerts[i]["alert_id"])


def build_tags_meta(model, series_map: dict, alerts: list) -> list:
    alert_tags = {a["tag"] for a in alerts}
    meta = []
    for tag in model.ker_point_tags:
        seg = series_map.get(tag)
        meta.append({
            "tag": tag, "name": model.all_point_dict.get(tag, tag),
            "n_samples": int(seg.actual.shape[0]) if seg else 0,
            "anomaly_count": int(seg.anomaly.sum()) if seg else 0,
            "rmse": round(float(np.sqrt(np.mean(seg.residual ** 2))), 4) if seg else None,
            "has_alert": tag in alert_tags,
        })
    for tag in REFERENCE_TAGS:
        seg = series_map.get(tag)
        if seg is None:
            continue
        meta.append({
            "tag": tag, "name": seg.name,
            "n_samples": int(seg.actual.shape[0]),
            "anomaly_count": 0, "rmse": None, "has_alert": False, "ref": True,
        })
    meta.sort(key=lambda m: (bool(m.get("ref")), -m["anomaly_count"], m["tag"]))
    return meta


# ---------------------------------------------------------------- 事件分类（单一事实源）
DISP_RE = re.compile(r"TTXSP([123])$")


def _s_key(active: dict) -> tuple:
    return tuple(sorted({m.group(1) for a in active.values()
                         if (m := DISP_RE.search(a["tag"]))}))


def split_event_windows(alerts: list, gap_min: int = 15) -> list:
    """状态机切分事件窗：状态 = 当前活跃告警的分散度组合（S1/S2/S3 子集）。"""
    points = []
    for a in alerts:
        try:
            s = pd.Timestamp(a["start_time"]).to_datetime64()
            e = pd.Timestamp(a["end_time"]).to_datetime64()
        except Exception:
            continue
        points.append((s, 1, a))
        points.append((e, -1, a))
    points.sort(key=lambda p: (p[0], p[1]))

    states, active, prev_t = [], {}, None
    for t, d, a in points:
        if prev_t is not None and active and t > prev_t:
            states.append((prev_t, t, _s_key(active)))
        if d == 1:
            active[a["alert_id"]] = a
        else:
            active.pop(a["alert_id"], None)
        prev_t = t

    gap = np.timedelta64(gap_min, "m")
    wins = []
    for st, en, key in states:
        if wins and wins[-1][2] == key and st - wins[-1][1] <= gap:
            wins[-1][1] = en
        else:
            wins.append([st, en, key])

    segs = sorted(((pd.Timestamp(a["start_time"]).to_datetime64(),
                    pd.Timestamp(a["end_time"]).to_datetime64(), a)
                   for a in alerts), key=lambda x: (x[0], x[1]))
    return [(st, en, [a for s0, e0, a in segs if s0 < en and e0 > st])
            for st, en, _ in wins]


def value_at(seg, t):
    dts = np.asarray(seg.dates)
    i = int(np.searchsorted(dts, t))
    j = min((k for k in (i - 1, i) if 0 <= k < len(dts)),
            key=lambda k: abs(dts[k] - t), default=None)
    if j is None or abs(dts[j] - t) > np.timedelta64(60, "s"):
        return None
    v = seg.actual[j]
    if np.isnan(v):
        return None
    return float(v), bool(seg.anomaly[j])


def _load_sync(result, ws, we, disp_tags, min_r: float = 0.6) -> bool:
    """窗内 ≥2 个异常分散度与机组负荷（DWATT）正相关（时间最近邻对齐）。"""
    load_tag = next((t for t in REFERENCE_TAGS if t.endswith("DWATT")), None)
    load = result.series.get(load_tag) if load_tag else None
    if load is None:
        return False
    lm = (load.dates >= ws) & (load.dates <= we)
    lt, lv = np.asarray(load.dates)[lm], load.actual[lm]
    keep = ~np.isnan(lv)
    lt, lv = lt[keep], lv[keep]
    if len(lv) < 10 or np.std(lv) < 1e-6:
        return False
    n_sync = 0
    for tag in disp_tags:
        seg = result.series.get(tag)
        if seg is None:
            continue
        m = (seg.dates >= ws) & (seg.dates <= we)
        dt, dv = np.asarray(seg.dates)[m], seg.actual[m]
        xs, ys = [], []
        for i in range(len(lt)):
            j = int(np.searchsorted(dt, lt[i]))
            best = min((k for k in (j - 1, j) if 0 <= k < len(dt)),
                       key=lambda k: abs(dt[k] - lt[i]), default=None)
            if best is None or abs(dt[best] - lt[i]) > np.timedelta64(60, "s"):
                continue
            if not np.isnan(dv[best]):
                xs.append(lv[i]); ys.append(dv[best])
        if len(xs) < 10 or np.std(ys) < 1e-6:
            continue
        if float(np.corrcoef(xs, ys)[0, 1]) >= min_r:
            n_sync += 1
    return n_sync >= 2


def _combo_label(s: tuple) -> str:
    if not s:
        return "其他测点异常"
    names = [f"S{k}" for k in s]
    if len(names) == 1:
        return f"{names[0]} 单独异常"
    if len(names) == 3:
        return "S1+S2+S3 全部异常"
    return "+".join(names) + " 同时异常"


SYNC_LABEL = "分散度随负荷同步增长"


def _cat_order(key) -> tuple:
    if key == ("sync",):
        return (2,)
    if not key:
        return (3,)
    return (0, len(key), key)


def _categorized_windows(result) -> list:
    cat = {}
    for ws, we, items in split_event_windows(result.alerts):
        disp_tags = [a["tag"] for a in items if DISP_RE.search(a["tag"])]
        key = tuple(sorted({m.group(1) for t in disp_tags
                            if (m := DISP_RE.search(t))}))
        sync = len(key) >= 2 and _load_sync(result, ws, we, disp_tags)
        cat.setdefault(("sync",) if sync else key, []).append((ws, we, items, sync))
    out, n = [], 0
    for key in sorted(cat, key=_cat_order):
        numbered = []
        for ws, we, items, sync in cat[key]:
            n += 1
            numbered.append((n, ws, we, items, sync))
        out.append((SYNC_LABEL if key == ("sync",) else _combo_label(key), numbered))
    return out


def categorized_events(result) -> list:
    """平铺事件列表（类别顺序、类别内按时间）：{no,label,start,end,alert_ids,load_sync}。"""
    return [{
        "no": no, "label": label,
        "start": pd.Timestamp(ws).isoformat(), "end": pd.Timestamp(we).isoformat(),
        "alert_ids": [a["alert_id"] for a in items], "load_sync": sync,
    } for label, wins in _categorized_windows(result)
      for no, ws, we, items, sync in wins]


# ---------------------------------------------------------------- 响应体
SEV_ORDER = {"critical": 0, "warning": 1, "info": 2}


def build_summary(result: AnalysisResult) -> dict:
    alerts = sorted(result.alerts,
                    key=lambda a: (SEV_ORDER.get(a["severity"], 9), a["start_time"]))
    return {"result_id": result.result_id, "file": result.file_name, "rows": result.rows,
            "date_range": result.date_range, "phase_counts": result.phase_counts,
            "win_size": result.win_size,
            "tags": result.tags_meta, "alerts": alerts,
            "alert_total": len(alerts),
            "events": categorized_events(result),
            "business": {"sensor_limit_n": len(result.business_raw.get("custom1") or []),
                         "control_limit_n": len(result.business_raw.get("custom2") or []),
                         "dead_point_n": len(result.business_raw.get("custom3") or [])}}


def series_payload(result: AnalysisResult, tag: str) -> dict:
    """单测点序列：前 win_size-1 个点 null 垫齐；超长均匀抽样（保留异常点）。"""
    seg = result.series.get(tag)
    if seg is None:
        raise ValueError(f"测点 {tag} 无推理结果")
    pad = result.win_size - 1
    n_all = len(result.dates_all)

    def padded(arr):
        return [None] * pad + [None if np.isnan(v) else round(float(v), 4) for v in arr]

    dates = result.dates_all
    cols = {
        "actual": padded(seg.actual),
        "anomaly": [0] * pad + [int(v) for v in seg.anomaly],
    }
    if seg.pred is not None:
        cols["pred"] = padded(seg.pred)
        cols["residual"] = padded(seg.residual)
    else:
        cols["pred"] = [None] * n_all
        cols["residual"] = [None] * n_all
    if seg.lower is not None:
        cols["lower"] = padded(seg.lower)
        cols["upper"] = padded(seg.upper)

    if n_all > SERIES_MAX_POINTS:
        stride = int(np.ceil(n_all / SERIES_MAX_POINTS))
        keep = set(range(0, n_all, stride))
        keep.add(n_all - 1)
        keep.update(np.flatnonzero(
            np.array([0] * pad + [int(v) for v in seg.anomaly]) == 1).tolist())
        keep = sorted(keep)
        dates = [dates[i] for i in keep]
        cols = {k: [v[i] for i in keep] for k, v in cols.items()}

    return {"tag": tag, "name": seg.name, "dates": dates,
            "n_samples": int(seg.actual.shape[0]),
            "anomaly_count": int(seg.anomaly.sum()),
            "is_ref": seg.pred is None, **cols}
