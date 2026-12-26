import json
from dataclasses import asdict
from pathlib import Path

from yayd.domain import ACTIVE, QUALITIES, Download, Settings


class Store:
    def __init__(self, directory: Path):
        self.path = directory / "state.json"

    def load(self) -> tuple[Settings, list[Download]]:
        if not self.path.exists():
            return Settings(), []
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            settings = Settings(**data["settings"])
            if settings.height not in {h for _, h in QUALITIES}:
                raise ValueError("Invalid saved quality.")
            if not 1 <= settings.concurrent <= 8:
                raise ValueError("Invalid saved concurrency.")
            if type(settings.pause_seconds) is not int or not 0 <= settings.pause_seconds <= 3600:
                raise ValueError("Invalid saved download pause.")
            items = [Download(**entry) for entry in data["downloads"]]
            for item in items:
                if item.status in ACTIVE:
                    item.status = "Paused"
                item.speed = 0
                item.eta = None
            return settings, items
        except (ValueError, TypeError, KeyError) as exc:
            raise ValueError(
                f"Saved state is invalid: {self.path}. Back it up or repair it before starting."
            ) from exc

    def save(self, settings: Settings, items: list[Download]):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(
                {"settings": asdict(settings), "downloads": [item.serialize() for item in items]},
                indent=2,
            ),
            encoding="utf-8",
        )
        temporary.replace(self.path)
