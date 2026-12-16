"""视频多模态：本机抽帧 → 视觉模型转写；缺 ffmpeg 时给出可操作提示。"""
import app.routers.multimodal as mm_router
import app.services.video_service as video_service

LLM_HEADERS = {"X-LLM-Provider": "zhipu", "X-LLM-Key": "sk-test-123456"}


class _FakeMultimodal:
    def __init__(self, ok: bool = True):
        self.ok = ok

    async def describe_image(self, image_b64: str, hint: str = ""):
        if not self.ok:
            return {"ok": False, "message": "视觉模型不可用"}
        return {"ok": True, "description": f"帧内容：{hint}", "model": "glm-4v-flash"}


def test_extract_frames_without_ffmpeg(monkeypatch):
    """没有 ffmpeg 时返回明确原因，交给上层给出安装提示。"""
    monkeypatch.setattr(video_service.shutil, "which", lambda _name: None)
    frames, reason = video_service.extract_frames("whatever.mp4")
    assert frames == []
    assert reason == "未检测到 ffmpeg"


def test_describe_video_requires_login(client):
    r = client.post(
        "/api/multimodal/describe-video",
        files={"file": ("demo.mp4", b"fake", "video/mp4")},
        headers=LLM_HEADERS,
    )
    assert r.status_code == 401


def test_describe_video_rejects_unknown_suffix(client, student_headers):
    r = client.post(
        "/api/multimodal/describe-video",
        files={"file": ("demo.txt", b"fake", "text/plain")},
        headers={**LLM_HEADERS, **student_headers},
    )
    assert r.status_code == 400
    assert "格式" in r.json()["detail"]


def test_describe_video_reports_missing_ffmpeg(client, student_headers, monkeypatch):
    monkeypatch.setattr(mm_router, "extract_frames", lambda _path: ([], "未检测到 ffmpeg"))
    r = client.post(
        "/api/multimodal/describe-video",
        files={"file": ("demo.mp4", b"fake", "video/mp4")},
        headers={**LLM_HEADERS, **student_headers},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is False
    assert "ffmpeg" in body["message"]


def test_describe_video_merges_frames(client, student_headers, monkeypatch):
    monkeypatch.setattr(mm_router, "extract_frames", lambda _path: (["AAA", "BBB"], ""))
    monkeypatch.setattr(mm_router, "get_multimodal", lambda _cfg: _FakeMultimodal())
    r = client.post(
        "/api/multimodal/describe-video",
        files={"file": ("demo.mp4", b"fake", "video/mp4")},
        data={"question": "这段推演讲了什么"},
        headers={**LLM_HEADERS, **student_headers},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["frames"] == 2
    assert "第 1 帧" in body["description"]
    assert "第 2 帧" in body["description"]


def test_describe_video_when_vision_unavailable(client, student_headers, monkeypatch):
    monkeypatch.setattr(mm_router, "extract_frames", lambda _path: (["AAA"], ""))
    monkeypatch.setattr(mm_router, "get_multimodal", lambda _cfg: _FakeMultimodal(ok=False))
    r = client.post(
        "/api/multimodal/describe-video",
        files={"file": ("demo.mp4", b"fake", "video/mp4")},
        headers={**LLM_HEADERS, **student_headers},
    )
    assert r.status_code == 200
    assert r.json()["ok"] is False


def test_video_duration_without_ffprobe(monkeypatch):
    monkeypatch.setattr(video_service.shutil, "which", lambda _name: None)
    assert video_service.video_duration("whatever.mp4") == 0.0
