"""多模态截图解析路由 — 只负责图片转写，讲解由对话 Agent 完成"""
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from app.core.llm_config import LLMConfig, require_llm_config
from app.services.multimodal_service import get_multimodal

router = APIRouter(prefix="/api/multimodal", tags=["多模态"])


class MultimodalRequest(BaseModel):
    image: str  # base64 或 data URL
    question: str = ""  # 用户关注点，用于决定提取重点


@router.post("/describe")
async def describe_image(req: MultimodalRequest, config: LLMConfig = Depends(require_llm_config)):
    """把截图转写为结构化文本（OCR / 代码 / 公式 / 结构），供对话 Agent 继续讲解。"""
    mm = get_multimodal(config)
    return await mm.describe_image(req.image, req.question)
