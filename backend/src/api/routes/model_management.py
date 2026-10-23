"""模型管理 API — LLM 多模型接入 + 机器学习算法模型纳管（admin 权限）。

PRD v2.0 八.1：litellm 式多模型接入（CRUD/联通测试/场景路由/Key 掩码）
与算法模型统一纳管，供能效智能分析、运行诊断、健康评估调用。
"""

from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel

from src.services import llm_model_service, model_registry_service

router = APIRouter()


def _check_admin(request: Request):
    role = getattr(request.state, "user_role", None)
    if role != "admin":
        raise HTTPException(403, "仅超级管理员可访问模型管理")


# ─────────────────────────────────────────────
# LLM 大模型接入管理
# ─────────────────────────────────────────────

class LlmModelPayload(BaseModel):
    name: str = ""
    base_url: str = ""
    api_key: str = ""
    model_name: str = ""
    temperature: float = 0.3
    max_tokens: int = 4000
    timeout: int = 120
    thinking_disabled: bool = True
    enabled: bool = True
    remark: str = ""


@router.get("/llm-models")
async def list_llm_models(request: Request):
    """模型列表（Key 掩码）+ 默认模型/场景路由 + 回退配置。"""
    _check_admin(request)
    return llm_model_service.list_models()


@router.post("/llm-models")
async def create_llm_model(request: Request, payload: LlmModelPayload):
    _check_admin(request)
    return llm_model_service.create_model(payload.model_dump())


@router.put("/llm-models/{model_id}")
async def update_llm_model(request: Request, model_id: str, payload: LlmModelPayload):
    _check_admin(request)
    entry = llm_model_service.update_model(model_id, payload.model_dump())
    if entry is None:
        raise HTTPException(404, "模型不存在")
    return entry


@router.delete("/llm-models/{model_id}")
async def delete_llm_model(request: Request, model_id: str):
    _check_admin(request)
    if not llm_model_service.delete_model(model_id):
        raise HTTPException(404, "模型不存在")
    return {"success": True}


@router.post("/llm-models/{model_id}/test")
async def test_llm_model(request: Request, model_id: str):
    """联通测试：极简 chat 请求，非空回复判定成功。"""
    _check_admin(request)
    return await llm_model_service.test_model(model_id)


class RoutingPayload(BaseModel):
    default_model_id: str | None = None
    scenario_routes: dict[str, str] | None = None


@router.put("/llm-models-routing")
async def set_llm_routing(request: Request, payload: RoutingPayload):
    """设置默认模型与场景路由。"""
    _check_admin(request)
    return llm_model_service.set_routing(payload.model_dump(exclude_none=False))


# ─────────────────────────────────────────────
# 机器学习算法模型纳管
# ─────────────────────────────────────────────

class MlModelPayload(BaseModel):
    name: str = ""
    model_type: str = "other"
    target: str = ""
    version: str = "v1"
    status: str = "enabled"
    file_path: str = ""
    description: str = ""


@router.get("/ml-models")
async def list_ml_models(request: Request):
    _check_admin(request)
    return model_registry_service.list_models()


@router.post("/ml-models")
async def create_ml_model(request: Request, payload: MlModelPayload):
    _check_admin(request)
    return model_registry_service.create_model(payload.model_dump())


@router.put("/ml-models/{model_id}")
async def update_ml_model(request: Request, model_id: str, payload: MlModelPayload):
    _check_admin(request)
    entry = model_registry_service.update_model(model_id, payload.model_dump())
    if entry is None:
        raise HTTPException(404, "模型不存在")
    return entry


@router.delete("/ml-models/{model_id}")
async def delete_ml_model(request: Request, model_id: str):
    _check_admin(request)
    if not model_registry_service.delete_model(model_id):
        raise HTTPException(404, "模型不存在")
    return {"success": True}
