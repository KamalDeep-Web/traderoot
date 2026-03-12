"""Lightweight memory manager for JSON-backed project memory.
Provides safe load/save operations and memory path helpers.
"""
from pathlib import Path
import json
import tempfile
import shutil
import os
from datetime import datetime

REPO_ROOT = Path(__file__).resolve().parents[1]
MEMORY_DIR = REPO_ROOT / 'memory'
EXCLUDED = {'.venv', '__pycache__'}


def ensure_memory_dir():
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)


def get_memory_path(filename: str) -> Path:
    ensure_memory_dir()
    return MEMORY_DIR / filename


def load_json(filename: str, default=None):
    """Load JSON from memory directory. Returns `default` if file missing or invalid."""
    path = get_memory_path(filename)
    if not path.exists():
        return default
    try:
        with path.open('r', encoding='utf-8') as fh:
            return json.load(fh)
    except Exception:
        return default


def save_json(filename: str, data):
    """Safely write JSON data to filename using an atomic replace."""
    path = get_memory_path(filename)
    path.parent.mkdir(parents=True, exist_ok=True)
    # write to a temp file in the same directory then move
    fd, tmp_path = tempfile.mkstemp(dir=str(path.parent), prefix=path.stem, suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as tmp:
            json.dump(data, tmp, indent=2, ensure_ascii=False)
        shutil.move(tmp_path, str(path))
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass
    return path


def list_memory_files():
    ensure_memory_dir()
    return [p.name for p in MEMORY_DIR.iterdir() if p.is_file()]


def timestamped_update(data: dict) -> dict:
    data.setdefault('_meta', {})
    data['_meta']['updated_at'] = datetime.utcnow().isoformat() + 'Z'
    return data
