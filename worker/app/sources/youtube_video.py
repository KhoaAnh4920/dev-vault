import json
import logging
import re
import subprocess
import sys
import tempfile
import threading
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote

from app.sources.http import get_json
from app.sources.text import youtube_id
from app.sources.youtube import fetch_snippets

log = logging.getLogger(__name__)
METADATA_TIMEOUT = 60
AUDIO_TIMEOUT = 300
MAX_AUDIO_BYTES = 25_000_000
MAX_STT_SECONDS = 68 * 60
AUDIO_FORMATS = "ba[ext=m4a][filesize<24M]/ba[ext=webm][filesize<24M]"
YT_DLP = (sys.executable, "-m", "yt_dlp", "--ignore-config", "--no-cache-dir", "--no-js-runtimes", "--no-playlist")
LINK_RE = re.compile(r"https?://[^\s<>\"']+")
TranscriptSource = Literal["captions", "stt", "none"]
Transcribe = Callable[[Path], str]
Progress = Callable[[str], None]
_download_lock = threading.Lock()


@dataclass(frozen=True)
class Segment:
    start: float
    text: str


@dataclass(frozen=True)
class Chapter:
    start: float
    title: str


@dataclass(frozen=True)
class YoutubeVideo:
    video_id: str
    url: str
    title: str = ""
    channel: str = ""
    duration: int = 0
    upload_date: str = ""
    description: str = ""
    is_live: bool = False
    chapters: list[Chapter] = field(default_factory=list)
    links: list[str] = field(default_factory=list)
    segments: list[Segment] = field(default_factory=list)
    transcript: str = ""
    language: str = ""
    transcript_source: TranscriptSource = "none"


def watch_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def clock(seconds: float) -> str:
    minutes, rest = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02d}:{rest:02d}" if hours else f"{minutes:02d}:{rest:02d}"


def run_yt_dlp(arguments: list[str], timeout: float) -> str:
    done = subprocess.run([*YT_DLP, *arguments], capture_output=True, text=True, timeout=timeout, check=False)
    if done.returncode:
        raise RuntimeError(done.stderr.strip()[-300:] or "yt-dlp failed")
    return done.stdout


def video_from_info(video_id: str, info: dict[str, Any]) -> YoutubeVideo:
    description = info.get("description") or ""
    return YoutubeVideo(
        video_id=video_id,
        url=watch_url(video_id),
        title=info.get("title") or "",
        channel=info.get("channel") or info.get("uploader") or "",
        duration=int(info.get("duration") or 0),
        upload_date=info.get("upload_date") or "",
        description=description,
        is_live=info.get("live_status") in ("is_live", "is_upcoming"),
        chapters=[Chapter(c.get("start_time") or 0, c.get("title") or "") for c in info.get("chapters") or []],
        links=list(dict.fromkeys(link.rstrip(".,;:!?)") for link in LINK_RE.findall(description))),
    )


def basic_metadata(video_id: str) -> YoutubeVideo:
    try:
        info = get_json(f"https://www.youtube.com/oembed?format=json&url={quote(watch_url(video_id), safe='')}")
    except Exception:
        return YoutubeVideo(video_id=video_id, url=watch_url(video_id))
    return video_from_info(video_id, {"title": info.get("title"), "channel": info.get("author_name")})


def fetch_metadata(video_id: str) -> YoutubeVideo:
    try:
        with _download_lock:
            output = run_yt_dlp(
                ["--skip-download", "--ignore-no-formats-error", "-J", watch_url(video_id)], METADATA_TIMEOUT
            )
        return video_from_info(video_id, json.loads(output))
    except Exception as exc:
        log.warning("youtube metadata failed for %s: %s", video_id, exc)
        return basic_metadata(video_id)


def fetch_captions(video_id: str) -> tuple[list[Segment], str]:
    try:
        fetched = fetch_snippets(video_id)
    except Exception as exc:
        log.info("no captions for %s: %s", video_id, type(exc).__name__)
        return [], ""
    segments = [Segment(s.start, " ".join(s.text.split())) for s in fetched if s.text.strip()]
    return segments, fetched.language_code


def download_audio(video_id: str, folder: Path) -> Path:
    arguments = ["-f", AUDIO_FORMATS, "-S", "+size", "--max-filesize", "25M", "--quiet", "--no-warnings"]
    with _download_lock:
        run_yt_dlp([*arguments, "-o", str(folder / "audio.%(ext)s"), watch_url(video_id)], AUDIO_TIMEOUT)
    file = next((path for path in folder.iterdir() if path.suffix in (".m4a", ".webm")), None)
    if not file or file.stat().st_size > MAX_AUDIO_BYTES:
        raise RuntimeError("no audio stream under the upload limit")
    return file


def transcribe_audio(video: YoutubeVideo, transcribe: Transcribe) -> str:
    if video.is_live or video.duration > MAX_STT_SECONDS:
        return ""
    try:
        with tempfile.TemporaryDirectory() as folder:
            return transcribe(download_audio(video.video_id, Path(folder))).strip()
    except Exception as exc:
        log.warning("speech to text failed for %s: %s: %s", video.video_id, type(exc).__name__, exc)
        return ""


def fetch_youtube_video(
    url: str, transcribe: Transcribe | None = None, progress: Progress = lambda _: None
) -> YoutubeVideo:
    video_id = youtube_id(url)
    if not video_id:
        raise ValueError(f"not a youtube video: {url}")
    video = fetch_metadata(video_id)
    segments, language = fetch_captions(video_id)
    if segments:
        text = " ".join(segment.text for segment in segments)
        return replace(video, segments=segments, language=language, transcript=text, transcript_source="captions")
    if not transcribe:
        return video
    progress("Video không có phụ đề, đang nghe audio…")
    text = transcribe_audio(video, transcribe)
    return replace(video, transcript=text, transcript_source="stt") if text else video
