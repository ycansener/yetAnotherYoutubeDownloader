import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

from PySide6.QtCore import QStandardPaths

QUALITIES = [
    ("Best available", 0),
    ("144p", 144),
    ("240p", 240),
    ("360p", 360),
    ("480p", 480),
    ("720p HD", 720),
    ("1080p Full HD", 1080),
    ("1440p (2K / QHD)", 1440),
    ("2160p (4K)", 2160),
    ("4320p (8K)", 4320),
]
ACTIVE = {"Preparing", "Downloading", "Merging"}


def is_youtube_bot_check(error: str) -> bool:
    message = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", error).casefold()
    message = " ".join(message.replace("\u2019", "'").replace("\u2018", "'").split())
    return bool(
        re.match(
            r"^(?:error:\s*)?(?:\[youtube(?::[\w-]+)?\]\s*[\w-]+:\s*)?"
            r"sign in to confirm (?:you're|you are) not a bot\b",
            message,
        )
    )


def youtube_url(value: str) -> str:
    value = value.strip()
    parsed = urlparse(value)
    host = (parsed.hostname or "").lower()
    if (
        parsed.scheme not in {"https", "http"}
        or host not in {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}
        or parsed.username
        or parsed.password
        or parsed.port not in {None, 80, 443}
    ):
        raise ValueError("Enter a YouTube video or playlist URL (https://...).")
    query = parse_qs(parsed.query)
    if not (
        (host == "youtu.be" and parsed.path.strip("/"))
        or (parsed.path == "/watch" and query.get("v"))
        or (parsed.path == "/playlist" and query.get("list"))
        or (parsed.path.startswith(("/shorts/", "/live/")) and len(parsed.path.split("/")) > 2)
    ):
        raise ValueError("This URL does not identify a video or playlist.")
    return value


def format_selector(height: int) -> str:
    if height not in {h for _, h in QUALITIES}:
        raise ValueError("Unsupported quality.")
    cap = f"[height<={height}]" if height else ""
    return f"bv{cap}+ba/b{cap}"


def writable_destination(value: str) -> str:
    if not value.strip():
        raise ValueError("Choose a download destination.")
    path = Path(value.strip()).expanduser()
    if not path.is_absolute():
        raise ValueError("Use an absolute local path, mounted network path, or Windows UNC path.")
    path.mkdir(parents=True, exist_ok=True)
    probe = path / f".yayd-write-test-{uuid4().hex}"
    try:
        with probe.open("xb") as handle:
            handle.write(b"")
    finally:
        probe.unlink(missing_ok=True)
    return str(path)


@dataclass
class Settings:
    destination: str = field(
        default_factory=lambda: (
            QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
            or str(Path.home() / "Downloads")
        )
    )
    height: int = 1080
    concurrent: int = 2
    pause_seconds: int = 0
    failover_cooldown_seconds: int = 300


@dataclass
class Download:
    title: str
    url: str
    destination: str
    height: int
    id: str = field(default_factory=lambda: uuid4().hex)
    status: str = "Queued"
    percent: float = 0
    speed: float = 0
    eta: float | None = None
    created: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    error: str = ""
    filename: str = ""
    actual_quality: str = ""
    retry_at: float | None = None
    bot_check_at: float | None = None

    def serialize(self):
        return asdict(self)
