"""统一接口资源管理 API — 第三方系统对接（admin）。

PRD v2.0 扩展功能：对接消缺系统、运维管理系统、点巡检系统等第三方系统。
提供接口资源 CRUD、在线接口调试（后端代理转发，规避浏览器 CORS）、调用日志。
"""

import base64
import json
import os
import time
import uuid
from datetime import datetime

import httpx
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel

router = APIRouter()

_BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data"))
_APIS_FILE = os.path.join(_BASE, "integration_apis.json")
_LOGS_FILE = os.path.join(_BASE, "integration_logs.json")
_MAX_LOGS = 500
_BODY_CAP = 65536  # 响应体最大保留 64KB
_LOG_EXCERPT = 2000  # 日志中请求/响应摘要截断

_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}
_AUTH_TYPES = {"none", "bearer", "basic", "apikey"}


def _check_admin(request: Request):
    role = getattr(request.state, "user_role", None)
    if role != "admin":
        raise HTTPException(403, "仅超级管理员可访问接口管理")


def _load_apis() -> list[dict]:
    if not os.path.exists(_APIS_FILE):
        return []
    try:
        with open(_APIS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return []


def _save_apis(apis: list[dict]):
    os.makedirs(_BASE, exist_ok=True)
    with open(_APIS_FILE, "w", encoding="utf-8") as f:
        json.dump(apis, f, ensure_ascii=False, indent=2)


def _load_logs() -> list[dict]:
    if not os.path.exists(_LOGS_FILE):
        return []
    try:
        with open(_LOGS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return []


def _save_logs(logs: list[dict]):
    os.makedirs(_BASE, exist_ok=True)
    with open(_LOGS_FILE, "w", encoding="utf-8") as f:
        json.dump(logs, f, ensure_ascii=False, indent=2)


def _mask(token: str) -> str:
    if not token:
        return ""
    if len(token) <= 8:
        return "****"
    return token[:4] + "****" + token[-4:]


def _masked_entry(entry: dict) -> dict:
    out = dict(entry)
    out["auth_token"] = _mask(entry.get("auth_token", ""))
    return out


def _append_log(log: dict):
    logs = _load_logs()
    logs.insert(0, log)
    if len(logs) > _MAX_LOGS:
        logs = logs[:_MAX_LOGS]
    _save_logs(logs)


def _sanitize_headers(headers: dict) -> dict:
    """日志脱敏：Authorization / *key* 类头只保留掩码。"""
    safe = {}
    for k, v in headers.items():
        lk = k.lower()
        if lk == "authorization" or "key" in lk or "token" in lk or lk.startswith("x-auth"):
            safe[k] = _mask(str(v))
        else:
            safe[k] = v
    return safe


def _parse_headers(raw: str) -> dict:
    """请求头 JSON 字符串 → dict，空/非法输入回退空 dict。"""
    raw = (raw or "").strip()
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return {str(k): str(v) for k, v in data.items()}
    except json.JSONDecodeError:
        pass
    raise HTTPException(422, "请求头不是合法的 JSON 对象，示例：{\"Content-Type\": \"application/json\"}")


def _apply_auth(entry: dict, headers: dict):
    auth_type = entry.get("auth_type", "none")
    token = entry.get("auth_token", "")
    if auth_type == "none" or not token:
        return
    if auth_type == "bearer":
        headers["Authorization"] = f"Bearer {token}"
    elif auth_type == "basic":
        headers["Authorization"] = "Basic " + base64.b64encode(token.encode("utf-8")).decode()
    elif auth_type == "apikey":
        headers[entry.get("header_key") or "X-API-Key"] = token


# ─────────────────────────────────────────────
# 接口资源 CRUD
# ─────────────────────────────────────────────

class ApiPayload(BaseModel):
    name: str
    system: str = "其他"
    method: str = "GET"
    url: str
    auth_type: str = "none"
    auth_token: str = ""
    header_key: str = ""
    headers: str = ""
    body: str = ""
    timeout: int = 15
    description: str = ""
    enabled: bool = True


def _validate(payload: ApiPayload):
    if not payload.name.strip():
        raise HTTPException(422, "接口名称不能为空")
    if payload.method.upper() not in _METHODS:
        raise HTTPException(422, f"不支持的请求方法: {payload.method}")
    if not payload.url.strip().startswith(("http://", "https://")):
        raise HTTPException(422, "URL 必须以 http:// 或 https:// 开头")
    if payload.auth_type not in _AUTH_TYPES:
        raise HTTPException(422, "认证方式仅支持 none / bearer / basic / apikey")
    if not 1 <= payload.timeout <= 120:
        raise HTTPException(422, "超时时间需在 1~120 秒之间")
    _parse_headers(payload.headers)  # 预校验 JSON 格式


@router.get("/apis")
async def list_apis(request: Request):
    _check_admin(request)
    apis = _load_apis()
    return {"apis": [_masked_entry(a) for a in apis]}


@router.post("/apis")
async def create_api(request: Request, payload: ApiPayload):
    _check_admin(request)
    _validate(payload)
    apis = _load_apis()
    if any(a["name"] == payload.name.strip() for a in apis):
        raise HTTPException(409, f"接口名称已存在: {payload.name}")
    now = datetime.now().isoformat(timespec="seconds")
    entry = payload.model_dump()
    entry.update({
        "id": uuid.uuid4().hex[:12],
        "name": payload.name.strip(),
        "method": payload.method.upper(),
        "created_at": now,
        "updated_at": now,
    })
    apis.append(entry)
    _save_apis(apis)
    return entry


@router.put("/apis/{api_id}")
async def update_api(request: Request, api_id: str, payload: ApiPayload):
    _check_admin(request)
    _validate(payload)
    apis = _load_apis()
    entry = next((a for a in apis if a["id"] == api_id), None)
    if entry is None:
        raise HTTPException(404, "接口不存在")
    if any(a["name"] == payload.name.strip() and a["id"] != api_id for a in apis):
        raise HTTPException(409, f"接口名称已存在: {payload.name}")
    # 前端回传的掩码 token 表示未修改，保留原值
    new_token = payload.auth_token
    if new_token and "****" in new_token:
        new_token = entry.get("auth_token", "")
    entry.update(payload.model_dump())
    entry["auth_token"] = new_token
    entry["name"] = payload.name.strip()
    entry["method"] = payload.method.upper()
    entry["updated_at"] = datetime.now().isoformat(timespec="seconds")
    _save_apis(apis)
    return entry


@router.delete("/apis/{api_id}")
async def delete_api(request: Request, api_id: str):
    _check_admin(request)
    apis = _load_apis()
    remain = [a for a in apis if a["id"] != api_id]
    if len(remain) == len(apis):
        raise HTTPException(404, "接口不存在")
    _save_apis(remain)
    return {"success": True}


# ─────────────────────────────────────────────
# 在线接口调试（后端代理转发）
# ─────────────────────────────────────────────

class DebugPayload(BaseModel):
    headers: str | None = None  # 覆盖请求头（JSON 字符串）
    body: str | None = None     # 覆盖请求体


@router.post("/apis/{api_id}/test")
async def test_api(request: Request, api_id: str, payload: DebugPayload | None = None):
    """在线调试：后端按接口配置发起真实请求并记录日志。"""
    _check_admin(request)
    entry = next((a for a in _load_apis() if a["id"] == api_id), None)
    if entry is None:
        raise HTTPException(404, "接口不存在")
    if not entry.get("enabled", True):
        raise HTTPException(422, "接口已停用，请先在编辑中启用")

    overrides = payload or DebugPayload()
    headers = _parse_headers(overrides.headers if overrides.headers is not None else entry.get("headers", ""))
    _apply_auth(entry, headers)
    body = overrides.body if overrides.body is not None else entry.get("body", "")
    method = entry["method"]
    url = entry["url"]
    timeout = min(max(entry.get("timeout", 15), 1), 120)

    log = {
        "id": uuid.uuid4().hex[:12],
        "api_id": api_id,
        "api_name": entry["name"],
        "system": entry.get("system", ""),
        "method": method,
        "url": url,
        "request_headers": json.dumps(_sanitize_headers(headers), ensure_ascii=False),
        "request_body": (body or "")[:_LOG_EXCERPT],
        "status_code": None,
        "ok": False,
        "elapsed_ms": 0,
        "response_excerpt": "",
        "error": "",
        "source": "debug",
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }

    t0 = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
            resp = await client.request(
                method, url, headers=headers,
                content=(body.encode("utf-8") if body and method != "GET" else None),
            )
        log["elapsed_ms"] = int((time.perf_counter() - t0) * 1000)
        log["status_code"] = resp.status_code
        log["ok"] = resp.is_success
        text = resp.text[:_BODY_CAP]
        log["response_excerpt"] = text[:_LOG_EXCERPT]
        result = {
            "success": True,
            "status_code": resp.status_code,
            "elapsed_ms": log["elapsed_ms"],
            "content_type": resp.headers.get("content-type", ""),
            "response_headers": dict(resp.headers),
            "response_body": text,
        }
    except httpx.TimeoutException as e:
        log["elapsed_ms"] = int((time.perf_counter() - t0) * 1000)
        log["error"] = f"请求超时（{timeout}s）: {e}"
        result = {"success": False, "elapsed_ms": log["elapsed_ms"], "error": log["error"]}
    except httpx.HTTPError as e:
        log["elapsed_ms"] = int((time.perf_counter() - t0) * 1000)
        log["error"] = f"请求失败: {e}"
        result = {"success": False, "elapsed_ms": log["elapsed_ms"], "error": log["error"]}

    _append_log(log)
    return result


# ─────────────────────────────────────────────
# 调用日志
# ─────────────────────────────────────────────

@router.get("/logs")
async def list_logs(request: Request, api_id: str = "", limit: int = 100, offset: int = 0):
    _check_admin(request)
    logs = _load_logs()
    if api_id:
        logs = [l for l in logs if l.get("api_id") == api_id]
    limit = min(max(limit, 1), 500)
    return {"total": len(logs), "logs": logs[offset:offset + limit]}


@router.delete("/logs")
async def clear_logs(request: Request, api_id: str = ""):
    _check_admin(request)
    logs = _load_logs()
    remain = [l for l in logs if api_id and l.get("api_id") != api_id] if api_id else []
    _save_logs(remain)
    return {"success": True, "removed": len(logs) - len(remain)}
