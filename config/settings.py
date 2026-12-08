"""Paths are independent of the caller's working directory."""
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from core.models import GradingRules

ROOT = Path(__file__).resolve().parents[1]

@dataclass(frozen=True)
class Settings:
    storage: Path = field(default_factory=lambda: Path(os.environ.get('DPSDPS_STORAGE', ROOT / 'storage')))
    host: str = field(default_factory=lambda: os.environ.get('DPSDPS_HOST', '127.0.0.1'))
    port: int = field(default_factory=lambda: int(os.environ.get('DPSDPS_PORT', '5000')))
    connection_timeout: int = 5
    task_timeout: int = 60
    heartbeat_interval: int = 2
    offline_timeout: int = 6
    max_retries: int = 2
    max_frame_bytes: int = 8 * 1024 * 1024
    chunk_bytes: int = 256 * 1024
    writer_queue_size: int = 128
    seed: int = 42

def load_rules(path: Path | None = None) -> GradingRules:
    data = json.loads((path or ROOT / 'config/grading_rules.json').read_text())
    return GradingRules(tuple(tuple(band) for band in data['bands']), data['pass_score'])
