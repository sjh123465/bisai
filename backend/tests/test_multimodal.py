"""多模态截图解析：图片只转写为文本，讲解交给对话 Agent（带来源）。"""
import asyncio

from app.core.llm_config import LLMConfig
from app.services.multimodal_service import get_multimodal


def _cfg(vision_model: str = "") -> LLMConfig:
    return LLMConfig(
        provider="deepseek",
        api_key="sk-test-123456",
        base_url="https://example.com/v1",
        model="chat",
        vision_model=vision_model,
    )


def test_describe_requires_vision_model():
    result = asyncio.run(get_multimodal(_cfg()).describe_image("data:image/png;base64,AAAA", "这是什么"))
    assert result["ok"] is False
    assert "GLM" in result["message"]


def test_describe_endpoint_requires_llm_key(client):
    r = client.post("/api/multimodal/describe", json={"image": "data:image/png;base64,AAAA"})
    assert r.status_code == 400


def test_describe_endpoint_rejects_non_vision_provider(client):
    r = client.post(
        "/api/multimodal/describe",
        json={"image": "data:image/png;base64,AAAA"},
        headers={"X-LLM-Provider": "deepseek", "X-LLM-Key": "sk-test-123456"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is False
    assert "glm" in body["message"].lower()


def test_describe_service_rejects_oversized_image():
    """超大 base64 图片在调用模型前就被拒绝，避免内存与额度被滥用"""
    cfg = _cfg(vision_model="glm-4v-flash")
    huge = "A" * (8 * 1024 * 1024 + 1)
    result = asyncio.run(get_multimodal(cfg).describe_image(huge))
    assert result["ok"] is False
    assert "过大" in result["message"]


def test_describe_endpoint_rejects_empty_image(client):
    r = client.post(
        "/api/multimodal/describe",
        json={"image": ""},
        headers={"X-LLM-Provider": "zhipu", "X-LLM-Key": "sk-test-123456"},
    )
    assert r.status_code == 200
    assert r.json()["ok"] is False
