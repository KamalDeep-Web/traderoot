"""File protection utilities for critical project files.

Provides integrity verification using SHA256 and an optional read-only
protection mechanism. Baseline hashes are stored under memory/.core_protector_baseline.json
so they can be compared on subsequent runs.
"""
from pathlib import Path
import hashlib
import json
import os
from typing import Dict, List
from loguru import logger

REPO_ROOT = Path(__file__).resolve().parents[2]
BASELINE_FILE = Path(REPO_ROOT) / 'memory' / '.core_protector_baseline.json'

DEFAULT_PROTECTED = [
    'memory/project_brain.json',
    'requirements.txt',
    'vector_store/code_index',
    '.env',
]


class FileProtector:
    _allow_override = False

    @classmethod
    def _hash_file(cls, p: Path) -> str:
        h = hashlib.sha256()
        try:
            with p.open('rb') as fh:
                for chunk in iter(lambda: fh.read(8192), b''):
                    h.update(chunk)
        except Exception:
            return ''
        return h.hexdigest()

    @classmethod
    def _hash_path(cls, path: str) -> str:
        p = Path(path)
        if not p.exists():
            return ''
        if p.is_file():
            return cls._hash_file(p)
        # directory: combine filenames and file hashes
        h = hashlib.sha256()
        for sub in sorted([str(x.relative_to(p)) for x in p.rglob('*') if x.is_file()]):
            h.update(sub.encode('utf-8'))
            fh = p / sub
            try:
                with fh.open('rb') as f:
                    for chunk in iter(lambda: f.read(8192), b''):
                        h.update(chunk)
            except Exception:
                continue
        return h.hexdigest()

    @classmethod
    def load_baseline(cls) -> Dict[str, str]:
        if BASELINE_FILE.exists():
            try:
                return json.loads(BASELINE_FILE.read_text(encoding='utf-8'))
            except Exception:
                return {}
        return {}

    @classmethod
    def save_baseline(cls, data: Dict[str, str]):
        try:
            BASELINE_FILE.parent.mkdir(parents=True, exist_ok=True)
            BASELINE_FILE.write_text(json.dumps(data, indent=2), encoding='utf-8')
        except Exception as e:
            logger.warning('Failed to write baseline: {}', e)

    @classmethod
    def compute_hashes(cls, paths: List[str]) -> Dict[str, str]:
        out = {}
        for p in paths:
            full = (REPO_ROOT / p).resolve()
            out[p] = cls._hash_path(str(full))
        return out

    @classmethod
    def verify_integrity(cls, paths: List[str] = None, update_baseline: bool = False):
        paths = paths or DEFAULT_PROTECTED
        baseline = cls.load_baseline()
        current = cls.compute_hashes(paths)
        mismatches = {}
        for k, v in current.items():
            if k not in baseline:
                # new entry
                mismatches[k] = {'status': 'new', 'hash': v}
            else:
                if baseline.get(k) != v:
                    mismatches[k] = {'status': 'mismatch', 'expected': baseline.get(k), 'hash': v}
        if update_baseline:
            # merge baseline with current
            baseline.update(current)
            cls.save_baseline(baseline)
        return mismatches

    @classmethod
    def allow_override(cls, flag: bool = True):
        cls._allow_override = bool(flag)

    @classmethod
    def set_read_only(cls, paths: List[str] = None):
        paths = paths or DEFAULT_PROTECTED
        for p in paths:
            full = (REPO_ROOT / p).resolve()
            try:
                if full.exists():
                    # attempt to remove write permissions for owner
                    mode = full.stat().st_mode
                    full.chmod(mode & ~0o222)
            except Exception as e:
                logger.warning('Failed to set read-only for {}: {}', full, e)
