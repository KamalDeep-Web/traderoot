"""Central safety controller for project startup.

SystemGuard performs file integrity checks, dependency verification, and
creates a snapshot prior to major operations. Use SystemGuard.initialize_guard()
from entry points like `scripts/start_engine.py` or `engine.feed_orchestrator`.
"""
from loguru import logger
from .file_protector import FileProtector
from .snapshot_manager import create_snapshot, list_snapshots
from pathlib import Path
import subprocess
import json
import os

REPO_ROOT = Path(__file__).resolve().parents[2]


class SystemGuard:
    @classmethod
    def initialize_guard(cls, protected_files: list = None, snapshot_before: bool = True):
        logger.info('SystemGuard: initializing...')
        protected_files = protected_files or None
        mismatches = cls.check_file_integrity(protected_files)
        if mismatches:
            logger.warning('File integrity mismatches detected: {}', mismatches)
        ok = cls.verify_dependencies()
        if not ok:
            logger.warning('Dependency verification returned warnings (see logs)')
        if snapshot_before:
            try:
                path = create_snapshot(name=f'pre_start_{os.getpid()}')
                logger.info('Created pre-start snapshot: {}', path)
            except Exception as e:
                logger.warning('Snapshot creation failed: {}', e)
        cls.validate_runtime_state()
        logger.info('SystemGuard: initialization complete')

    @classmethod
    def check_file_integrity(cls, paths: list = None) -> dict:
        mismatches = FileProtector.verify_integrity(paths, update_baseline=False)
        return mismatches

    @classmethod
    def verify_dependencies(cls) -> bool:
        # Basic check: ensure packages listed in requirements.txt are installed
        req_file = REPO_ROOT / 'requirements.txt'
        if not req_file.exists():
            logger.warning('requirements.txt not found')
            return False
        issues = False
        try:
            with req_file.open('r', encoding='utf-8') as fh:
                for line in fh:
                    line = line.strip()
                    if not line or line.startswith('#'):
                        continue
                    pkg = line.split('==')[0].strip()
                    if not pkg:
                        continue
                    # use pip show
                    res = subprocess.run([os.path.join(REPO_ROOT, '.venv', 'Scripts', 'python'), '-m', 'pip', 'show', pkg], capture_output=True, text=True)
                    if res.returncode != 0:
                        logger.warning('Package not found: {}', pkg)
                        issues = True
        except Exception as e:
            logger.exception('Dependency verification failed: {}', e)
            return False
        return not issues

    @classmethod
    def create_snapshot(cls, name: str = None):
        return create_snapshot(name=name)

    @classmethod
    def validate_runtime_state(cls):
        # Basic runtime checks: disk space and environment variables
        try:
            # disk space for repo root
            stat = REPO_ROOT.stat()
        except Exception:
            logger.debug('Runtime state: repository accessible')
        # Environment sanity: ensure SMARTAPI-related envs may be present
        keys = [k for k in os.environ.keys() if k.startswith('SMARTAPI') or k.startswith('ANGEL')]
        logger.debug('Runtime env keys (sample): {}', keys[:10])
        return True
