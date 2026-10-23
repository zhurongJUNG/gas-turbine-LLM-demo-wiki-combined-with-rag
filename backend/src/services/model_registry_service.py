"""机器学习算法模型统一纳管 — PRD v2.0 八.1。

JSON 文件存储（data/ml_models.json）。统一纳管 XGBoost 异动检测、
动态基准值回归等算法模型，供能效智能分析、运行诊断、健康评估
模块通过模型注册表按 ID 调用。本期提供注册/状态管理界面，
推理调用随运行诊断模块（Phase 4.4）接入。
"""

import os
import time
import threading

_LOCK = threading.Lock()

MODEL_TYPES = ["xgb", "rrcf", "regression", "timeseries", "other"]
TYPE_LABELS = {
    "xgb": "XGBoost 残差检测",
    "rrcf": "RRCF 异常检测",
    "regression": "回归/基准值模型",
    "timeseries": "时序预测模型",
    "other": "其他",
}


def _store_path() -> str:
    base = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data"))
    os.makedirs(base, exist_ok=True)
    return os.path.join(base, "ml_models.json")


def _load() -> dict:
    path = _store_path()
    if not os.path.exists(path):
        return {"models": []}
    import json
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) and "models" in data else {"models": []}
    except Exception:
        return {"models": []}


def _save(data: dict) -> None:
    import json
    path = _store_path()
    with _LOCK:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)


def _normalize(entry: dict) -> dict:
    import uuid
    return {
        "id": entry.get("id") or uuid.uuid4().hex[:8],
        "name": entry.get("name", "").strip() or "未命名模型",
        "model_type": entry.get("model_type") if entry.get("model_type") in MODEL_TYPES else "other",
        "target": entry.get("target", "").strip(),          # 适用机组/测点组
        "version": entry.get("version", "").strip() or "v1",
        "status": "enabled" if entry.get("status", "enabled") == "enabled" else "disabled",
        "file_path": entry.get("file_path", "").strip(),    # 权重文件路径
        "description": entry.get("description", ""),
        "created_at": entry.get("created_at") or time.strftime("%Y-%m-%d %H:%M:%S"),
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }


def list_models() -> dict:
    data = _load()
    return {
        "models": data["models"],
        "total": len(data["models"]),
        "type_options": [{"key": t, "label": TYPE_LABELS[t]} for t in MODEL_TYPES],
    }


def get_model(model_id: str) -> dict | None:
    for m in _load()["models"]:
        if m["id"] == model_id:
            return m
    return None


def create_model(payload: dict) -> dict:
    data = _load()
    entry = _normalize({**payload, "id": None})
    data["models"].append(entry)
    _save(data)
    return entry


def update_model(model_id: str, payload: dict) -> dict | None:
    data = _load()
    for i, m in enumerate(data["models"]):
        if m["id"] == model_id:
            merged = {**m, **{k: v for k, v in payload.items() if k not in ("id", "created_at")}}
            entry = _normalize(merged)
            entry["id"] = model_id
            entry["created_at"] = m.get("created_at")
            data["models"][i] = entry
            _save(data)
            return entry
    return None


def delete_model(model_id: str) -> bool:
    data = _load()
    before = len(data["models"])
    data["models"] = [m for m in data["models"] if m["id"] != model_id]
    if len(data["models"]) == before:
        return False
    _save(data)
    return True
