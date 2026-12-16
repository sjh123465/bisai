"""多模态截图解析服务 — 使用用户自己的远程 Key。

DeepSeek 不支持视觉；选择智谱 GLM 时复用同一个 Key 调用 glm-4v-flash。
服务端不保存任何 Key。

职责边界：这里只把图片转成结构化文本（OCR / 结构识别），
讲解由对话 Agent 结合 GraphRAG 与工具完成，保证回答带参考来源。
"""
import httpx
from app.core.llm_config import LLMConfig
from app.core.logger import get_logger

logger = get_logger("multimodal")

DESCRIBE_PROMPT = (
    "你是计算机学科的多模态截图解析器。请把图片转写成结构化文本，供后续教学 Agent 使用：\n"
    "1. 图片类型（代码截图 / 算法流程图 / 数据结构示意图 / 公式 / 题目 / 手写笔记等）；\n"
    "2. 图片中的全部文字与代码，代码用 ``` 围栏原样转录；公式用 LaTeX；\n"
    "3. 图中涉及的算法、数据结构或关键步骤；\n"
    "4. 若为题目，完整抄写题干与选项。\n"
    "只输出提取结果，不要解题，不要寒暄。"
)

MAX_DESCRIPTION_CHARS = 8000
# base64 图片上限约 8 MB（≈6 MB 原图），避免超大请求占用内存并转发给模型
MAX_IMAGE_CHARS = 8 * 1024 * 1024


class MultimodalService:
    def __init__(self, config: LLMConfig):
        self.config = config

    def _resolve_vendor(self) -> dict | None:
        if not self.config.has_vision:
            return None
        return {
            "api_key": self.config.api_key,
            "base_url": self.config.base_url,
            "models": [self.config.vision_model],
        }

    async def describe_image(self, image_b64: str, hint: str = "") -> dict:
        """调用视觉模型把图片转写为结构化文本（不直接回答用户问题）。

        image_b64: base64 编码的图片（可带 data: 前缀）
        hint: 用户关注点，用于决定提取重点
        """
        if not image_b64:
            return {"ok": False, "message": "未收到图片内容，请重新上传。"}
        if len(image_b64) > MAX_IMAGE_CHARS:
            return {
                "ok": False,
                "message": f"图片过大（上限约 {MAX_IMAGE_CHARS // (1024 * 1024)}MB），请压缩或裁剪后再上传。",
            }

        vendor = self._resolve_vendor()
        if vendor is None:
            return {
                "ok": False,
                "message": "当前选择的模型提供方不支持图片理解。请在「模型设置」中切换到智谱 GLM（同一 Key 即可使用视觉模型）。",
            }

        prompt = DESCRIBE_PROMPT
        if hint.strip():
            prompt += f"\n\n用户关注点（用于决定提取重点）：{hint.strip()}"

        url = f"{vendor['base_url'].rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {vendor['api_key']}",
            "Content-Type": "application/json",
        }

        # 兼容两种入参：完整 data URL 或裸 base64（裸 base64 默认按 png 处理）
        if image_b64.startswith("data:"):
            image_url_value = image_b64
        else:
            image_url_value = f"data:image/png;base64,{image_b64}"

        last_err = ""
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(60.0)) as client:
                # 依次尝试候选模型，第一个成功的就直接返回
                for model in vendor["models"]:
                    # OCR 类模型不支持 system 角色，把提示词并入用户消息
                    if "ocr" in model.lower():
                        messages = [{
                            "role": "user",
                            "content": [
                                {"type": "text", "text": prompt},
                                {"type": "image_url", "image_url": {"url": image_url_value}},
                            ],
                        }]
                    else:
                        messages = [
                            {"role": "system", "content": prompt},
                            {
                                "role": "user",
                                "content": [
                                    {"type": "text", "text": "请解析这张图片。"},
                                    {"type": "image_url", "image_url": {"url": image_url_value}},
                                ],
                            },
                        ]
                    payload = {
                        "model": model,
                        "messages": messages,
                        "temperature": 0.2,
                    }
                    # Omni 系列必须显式声明只返回文本，否则会尝试输出音频
                    if "omni" in model.lower():
                        payload["modalities"] = ["text"]
                    resp = await client.post(url, headers=headers, json=payload)
                    if resp.status_code == 200:
                        data = resp.json()
                        description = (data["choices"][0]["message"]["content"] or "").strip()
                        if not description:
                            last_err = f"{model} -> 空结果"
                            continue
                        logger.info(f"✅ 图片解析成功: {model}")
                        return {
                            "ok": True,
                            "description": description[:MAX_DESCRIPTION_CHARS],
                            "model": model,
                        }

                    last_err = f"{model} -> {resp.status_code}"
                    logger.warning(f"多模态模型 {model} 不可用({resp.status_code})，尝试下一个")

                return {
                    "ok": False,
                    "message": (
                        f"视觉模型暂时不可用（{last_err or '未知错误'}）。"
                        "请检查智谱 API Key 是否已开通 glm-4v-flash，或稍后重试。"
                    ),
                }
        except Exception as e:
            logger.error(f"多模态异常: {e}")
            return {"ok": False, "message": f"调用异常: {e}"}


def get_multimodal(config: LLMConfig) -> MultimodalService:
    return MultimodalService(config)
