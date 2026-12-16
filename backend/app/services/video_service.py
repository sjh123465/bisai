"""视频多模态服务 — 本地抽取关键帧，再交给视觉模型转写。

设计取舍：
- 只在本机抽帧，原视频不上传云端，便于“视频不出本机”的隐私叙事；
- ffmpeg 是可选依赖：没有安装时明确告知并建议改用截图，而不是静默失败；
- 关键帧取开头 / 中段 / 结尾三处，覆盖板书与代码的演进过程。
"""
import base64
import os
import shutil
import subprocess
import tempfile
from typing import Optional

from app.core.logger import get_logger

logger = get_logger("video")

MAX_VIDEO_MB = 60
MAX_FRAMES = 3
FRAME_MAX_WIDTH = 640
# 相对时间点：10% / 45% / 85%
FRAME_POSITIONS = (0.10, 0.45, 0.85)
ALLOWED_SUFFIXES = {".mp4", ".mov", ".webm", ".mkv", ".avi"}


def ffmpeg_path() -> Optional[str]:
    return shutil.which("ffmpeg")


def ffprobe_path() -> Optional[str]:
    return shutil.which("ffprobe")


def video_duration(path: str) -> float:
    """读取视频时长（秒）；ffprobe 不可用或解析失败返回 0。"""
    probe = ffprobe_path()
    if not probe:
        return 0.0
    try:
        out = subprocess.run(
            [probe, "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", path],
            capture_output=True, text=True, timeout=20,
        )
        return max(0.0, float((out.stdout or "").strip() or 0))
    except Exception:
        return 0.0


def extract_frames(path: str) -> tuple[list[str], str]:
    """抽取关键帧。

    返回 (base64 编码的 jpeg 列表, 失败原因)。失败原因非空表示不可用，
    其中「未检测到 ffmpeg」可被上层识别为环境缺依赖。
    """
    binary = ffmpeg_path()
    if not binary:
        return [], "未检测到 ffmpeg"
    duration = video_duration(path)
    frames: list[str] = []
    with tempfile.TemporaryDirectory(prefix="cm_video_") as workdir:
        for idx, ratio in enumerate(FRAME_POSITIONS):
            out_path = os.path.join(workdir, f"frame{idx}.jpg")
            args = [binary, "-hide_banner", "-loglevel", "error", "-y"]
            if duration:
                args += ["-ss", f"{max(0.0, duration * ratio):.2f}"]
            args += [
                "-i", path, "-frames:v", "1",
                "-vf", f"scale='min({FRAME_MAX_WIDTH},iw)':-2", out_path,
            ]
            try:
                subprocess.run(args, capture_output=True, timeout=60)
            except Exception as e:
                logger.warning(f"视频抽帧失败（第 {idx + 1} 帧）: {e}")
                continue
            if os.path.exists(out_path) and os.path.getsize(out_path) > 0:
                with open(out_path, "rb") as f:
                    frames.append(base64.b64encode(f.read()).decode())
            if len(frames) >= MAX_FRAMES:
                break
    if not frames:
        return [], "视频解码失败"
    return frames, ""
