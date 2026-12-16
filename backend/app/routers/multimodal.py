"""多模态解析路由 — 图片 / 视频关键帧转写；讲解仍由对话 Agent 完成"""
import os
import tempfile

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from app.core.llm_config import LLMConfig, require_llm_config
from app.core.security import get_current_user
from app.services.multimodal_service import MAX_DESCRIPTION_CHARS, MAX_IMAGE_CHARS, get_multimodal
from app.services.video_service import ALLOWED_SUFFIXES, MAX_VIDEO_MB, extract_frames

router = APIRouter(prefix="/api/multimodal", tags=["多模态"])

MAX_VIDEO_BYTES = MAX_VIDEO_MB * 1024 * 1024


class MultimodalRequest(BaseModel):
    # 上限与 service 保持一致，超长请求在参数校验阶段就被拒绝
    image: str = Field(..., max_length=MAX_IMAGE_CHARS, description="base64 或 data URL")
    question: str = Field("", max_length=500, description="用户关注点，用于决定提取重点")


@router.post("/describe")
async def describe_image(req: MultimodalRequest, config: LLMConfig = Depends(require_llm_config)):
    """把截图转写为结构化文本（OCR / 代码 / 公式 / 结构），供对话 Agent 继续讲解。"""
    mm = get_multimodal(config)
    return await mm.describe_image(req.image, req.question)


async def _spool_video(file: UploadFile) -> str:
    """把上传的视频分块落到临时文件，超限立即中断，避免整体读进内存。"""
    suffix = os.path.splitext(file.filename or "")[1].lower()
    fd, tmp_path = tempfile.mkstemp(suffix=suffix or ".mp4", prefix="cm_upload_")
    os.close(fd)
    total = 0
    try:
        with open(tmp_path, "wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_VIDEO_BYTES:
                    raise HTTPException(status_code=413, detail=f"视频超过 {MAX_VIDEO_MB}MB 上限")
                out.write(chunk)
    except Exception:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise
    return tmp_path


@router.post("/describe-video")
async def describe_video(
    file: UploadFile = File(...),
    question: str = Form("", max_length=500),
    config: LLMConfig = Depends(require_llm_config),
    _user: dict = Depends(get_current_user),
):
    """把教学视频的关键帧转写为结构化文本（只在本机抽帧，原视频不上传）。"""
    suffix = os.path.splitext(file.filename or "")[1].lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(status_code=400, detail=f"暂不支持的视频格式：{suffix or '未知'}")

    tmp_path = await _spool_video(file)
    try:
        frames, reason = extract_frames(tmp_path)
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

    if not frames:
        if reason == "未检测到 ffmpeg":
            return {
                "ok": False,
                "message": "本机未安装 ffmpeg，无法抽取视频关键帧。请安装 ffmpeg，或改用「截图提问」。",
            }
        return {"ok": False, "message": f"视频解析失败（{reason}），请换一个更常见的 mp4 文件。"}

    mm = get_multimodal(config)
    parts: list[str] = []
    used = 0
    for idx, frame in enumerate(frames):
        hint = f"{question.strip()}（视频第 {idx + 1} 帧）" if question.strip() else f"视频第 {idx + 1} 帧"
        res = await mm.describe_image(frame, hint)
        if res.get("ok"):
            parts.append(f"### 第 {idx + 1} 帧\n{str(res.get('description', '')).strip()}")
            used += 1

    if not parts:
        return {"ok": False, "message": "视觉模型暂时不可用，未能转写视频关键帧。"}

    return {
        "ok": True,
        "description": "\n\n".join(parts)[:MAX_DESCRIPTION_CHARS],
        "frames": used,
    }
