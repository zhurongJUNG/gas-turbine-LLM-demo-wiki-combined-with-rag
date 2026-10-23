"""LLM 多模型接入管理（litellm 式）— PRD v2.0 八.1。

JSON 文件存储（data/llm_models.json），支持：
- 多模型条目 CRUD（公网 API 与本地模型，OpenAI 兼容端点）
- 联通测试（httpx 异步探测，非空回复判定）
- 默认模型 + 按场景路由（chat / root_cause / wiki / analysis）
- Key 掩码回显（回存时掩码值不覆盖真实 Key）

未配置任何模型时，回退到 .env 的单模型配置（zhipu 优先 → OLLAMA），
保证零配置向后兼容。
"""

import os
import time
import uuid
import threading
from typing import Any

_LOCK = threading.Lock()

# 场景常量：与前端模型管理页的场景选项一致
SCENARIOS = ["chat", "root_cause", "wiki", "analysis"]
SCENARIO_LABELS = {
    "chat": "智能对话",
    "root_cause": "根因诊断",
    "wiki": "知识库生成",
    "analysis": "分析问答",
}


def _store_path() -> str:
    base = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data"))
    os.makedirs(base, exist_ok=True)
    return os.path.join(base, "llm_models.json")


def _empty_store() -> dict:
    return {"models": [], "default_model_id": None, "scenario_routes": {}}


def _load() -> dict:
    path = _store_path()
    if not os.path.exists(path):
        return _empty_store()
    import json
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict) or "models" not in data:
            return _empty_store()
        return data
    except Exception:
        return _empty_store()


def _save(data: dict) -> None:
    import json
    path = _store_path()
    with _LOCK:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)


def mask_key(key: str) -> str:
    """Key 掩码：保留前 4 后 4，中间 ****。短 Key 全掩。"""
    if not key:
        return ""
    if len(key) <= 8:
        return "****"
    return f"{key[:4]}****{key[-4:]}"


def _mask_entry(entry: dict) -> dict:
    out = dict(entry)
    out["api_key"] = mask_key(entry.get("api_key", ""))
    out["has_key"] = bool(entry.get("api_key"))
    return out


def _normalize(entry: dict) -> dict:
    """补全默认字段，保证条目结构稳定。"""
    return {
        "id": entry.get("id") or uuid.uuid4().hex[:8],
        "name": entry.get("name", "").strip() or "未命名模型",
        "base_url": (entry.get("base_url") or "").strip().rstrip("/"),
        "api_key": entry.get("api_key") or "",
        "model_name": (entry.get("model_name") or "").strip(),
        "temperature": float(entry.get("temperature", 0.3)),
        "max_tokens": int(entry.get("max_tokens") or 4000),
        "timeout": int(entry.get("timeout") or 120),
        "thinking_disabled": bool(entry.get("thinking_disabled", True)),
        "enabled": bool(entry.get("enabled", True)),
        "remark": entry.get("remark", ""),
        "created_at": entry.get("created_at") or time.strftime("%Y-%m-%d %H:%M:%S"),
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }


# ---------- 查询 ----------

def list_models() -> dict:
    data = _load()
    models = [_mask_entry(m) for m in data["models"]]
    return {
        "models": models,
        "total": len(models),
        "default_model_id": data.get("default_model_id"),
        "scenario_routes": data.get("scenario_routes", {}),
        "scenarios": [{"key": s, "label": SCENARIO_LABELS[s]} for s in SCENARIOS],
        "fallback": _fallback_info(),
    }


def get_entry(model_id: str) -> dict | None:
    data = _load()
    for m in data["models"]:
        if m["id"] == model_id:
            return m
    return None


def _fallback_info() -> dict:
    """零配置时的回退端点信息（不泄露 Key）。"""
    from src.config import get_settings
    s = get_settings()
    return {
        "base_url": s.active_llm_base_url,
        "model_name": s.active_llm_model_name,
        "source": "zhipu" if s.is_zhipu else ("ollama" if s.llm_base_url else "default"),
    }


def get_chat_config(scenario: str = "chat") -> dict | None:
    """按场景取 LLM 连接配置（base_url / api_key / model_name / 参数）。

    返回 None 表示未配置任何模型条目，调用方回退到 .env 配置。
    优先级：场景路由 → 默认模型 → None（回退）。
    """
    data = _load()
    routes = data.get("scenario_routes", {})
    target_id = routes.get(scenario) or data.get("default_model_id")
    if not target_id:
        return None
    for m in data["models"]:
        if m["id"] == target_id and m.get("enabled", True):
            return {
                "base_url": m["base_url"],
                "api_key": m.get("api_key") or "empty",
                "model": m["model_name"],
                "temperature": m.get("temperature", 0.3),
                "max_tokens": m.get("max_tokens", 4000),
                "timeout": m.get("timeout", 120),
                "extra_body": {"thinking": {"type": "disabled"}} if m.get("thinking_disabled") else None,
            }
    return None


# ---------- 增删改 ----------

def create_model(payload: dict) -> dict:
    data = _load()
    entry = _normalize({**payload, "id": None})
    data["models"].append(entry)
    if data.get("default_model_id") is None:
        data["default_model_id"] = entry["id"]
    _save(data)
    return _mask_entry(entry)


def update_model(model_id: str, payload: dict) -> dict | None:
    data = _load()
    for i, m in enumerate(data["models"]):
        if m["id"] == model_id:
            merged = {**m, **{k: v for k, v in payload.items() if k not in ("id", "created_at")}}
            # 掩码 Key 不覆盖真实 Key
            if "api_key" in payload and "****" in str(payload.get("api_key", "")):
                merged["api_key"] = m.get("api_key", "")
            entry = _normalize(merged)
            entry["id"] = model_id
            entry["created_at"] = m.get("created_at")
            data["models"][i] = entry
            _save(data)
            return _mask_entry(entry)
    return None


def delete_model(model_id: str) -> bool:
    data = _load()
    before = len(data["models"])
    data["models"] = [m for m in data["models"] if m["id"] != model_id]
    if len(data["models"]) == before:
        return False
    if data.get("default_model_id") == model_id:
        data["default_model_id"] = data["models"][0]["id"] if data["models"] else None
    routes = data.get("scenario_routes", {})
    data["scenario_routes"] = {s: mid for s, mid in routes.items() if mid != model_id}
    _save(data)
    return True


def set_routing(payload: dict) -> dict:
    """设置默认模型与场景路由。model_id 为 None 表示清除该路由。"""
    data = _load()
    valid_ids = {m["id"] for m in data["models"]}
    if "default_model_id" in payload:
        did = payload.get("default_model_id")
        data["default_model_id"] = did if did in valid_ids else None
    if "scenario_routes" in payload and isinstance(payload["scenario_routes"], dict):
        routes = {}
        for s, mid in payload["scenario_routes"].items():
            if s in SCENARIOS and mid in valid_ids:
                routes[s] = mid
        data["scenario_routes"] = routes
    _save(data)
    return {
        "default_model_id": data["default_model_id"],
        "scenario_routes": data["scenario_routes"],
    }


# ---------- 联通测试 ----------

async def test_model(model_id: str) -> dict:
    """联通测试：发一条极简 chat 请求，非空回复判定成功。"""
    entry = get_entry(model_id)
    if not entry:
        return {"success": False, "error": "模型不存在"}
    if not entry.get("base_url") or not entry.get("model_name"):
        return {"success": False, "error": "端点或模型名未配置"}

    import httpx
    url = f"{entry['base_url'].rstrip('/')}/chat/completions"
    headers = {"Authorization": f"Bearer {entry.get('api_key') or 'empty'}"}
    body: dict[str, Any] = {
        "model": entry["model_name"],
        "messages": [{"role": "user", "content": "ping"}],
        "max_tokens": 8,
        "temperature": 0,
    }
    if entry.get("thinking_disabled"):
        # 推理型模型：关闭思考，避免测试请求长时间思考
        body["thinking"] = {"type": "disabled"}

    start = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=min(entry.get("timeout", 120), 60)) as client:
            resp = await client.post(url, json=body, headers=headers)
        latency_ms = int((time.monotonic() - start) * 1000)
        if resp.status_code != 200:
            return {"success": False, "latency_ms": latency_ms,
                    "error": f"HTTP {resp.status_code}: {resp.text[:200]}"}
        content = (resp.json().get("choices") or [{}])[0].get("message", {}).get("content", "")
        if not str(content).strip():
            return {"success": False, "latency_ms": latency_ms,
                    "error": "端点返回 200 但回复为空（检查 Key 是否有效）"}
        # 测试成功后更新 last_check
        data = _load()
        for m in data["models"]:
            if m["id"] == model_id:
                m["last_check"] = time.strftime("%Y-%m-%d %H:%M:%S")
                m["status"] = "online"
        _save(data)
        return {"success": True, "latency_ms": latency_ms,
                "reply_preview": str(content)[:60],
                "last_check": time.strftime("%Y-%m-%d %H:%M:%S")}
    except Exception as e:
        return {"success": False, "error": f"连接失败: {e}"}
