"""Snapshot manager for project recovery.

Creates timestamped snapshots of important directories and files under
`snapshots/` and provides restore/list helpers.
"""
from pathlib import Path
import shutil
import datetime
import json
from loguru import logger

REPO_ROOT = Path(__file__).resolve().parents[2]
SNAP_ROOT = REPO_ROOT / 'snapshots'


def _ts():
    return datetime.datetime.utcnow().strftime('%Y_%m_%d_%H_%M_%S')


def create_snapshot(name: str = None, include_env: bool = False) -> str:
    name = name or f'snapshot_{_ts()}'
    dest = SNAP_ROOT / name
    try:
        dest.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        dest = SNAP_ROOT / f'{name}_{_ts()}'
        dest.mkdir(parents=True, exist_ok=True)

    # copy memory
    try:
        shutil.copytree(REPO_ROOT / 'memory', dest / 'memory')
    except Exception as e:
        logger.warning('Could not copy memory: {}', e)

    # copy vector_store
    try:
        shutil.copytree(REPO_ROOT / 'vector_store', dest / 'vector_store')
    except Exception as e:
        logger.warning('Could not copy vector_store: {}', e)

    # copy config files
    for fn in ('requirements.txt', '.env.example'):
        try:
            src = REPO_ROOT / fn
            if src.exists():
                shutil.copy2(src, dest / src.name)
        except Exception as e:
            logger.warning('Could not copy %s: %s', fn, e)

    # optionally include .env (sensitive)
    if include_env:
        try:
            src = REPO_ROOT / '.env'
            if src.exists():
                shutil.copy2(src, dest / '.env')
        except Exception as e:
            logger.warning('Could not copy .env: {}', e)

    # export token registry separately for easy inspection
    try:
        import json
        from brain.project_brain import ProjectBrain
        pb = ProjectBrain()
        brain = pb.load_project_brain() or {}
        tr = brain.get('modules', {}).get('token_registry', {})
        with (dest / 'token_registry.json').open('w', encoding='utf-8') as fh:
            json.dump(tr, fh, indent=2)
    except Exception as e:
        logger.warning('Could not export token registry: {}', e)

    # write metadata
    meta = {'created_at': datetime.datetime.utcnow().isoformat() + 'Z', 'name': name}
    with (dest / 'snapshot_meta.json').open('w', encoding='utf-8') as fh:
        json.dump(meta, fh, indent=2)

    return str(dest)


def list_snapshots():
    if not SNAP_ROOT.exists():
        return []
    outs = []
    for p in sorted(SNAP_ROOT.iterdir()):
        if p.is_dir():
            outs.append(p.name)
    return outs


def restore_snapshot(name: str, restore_memory: bool = True, restore_vector: bool = False) -> bool:
    src = SNAP_ROOT / name
    if not src.exists():
        return False
    try:
        if restore_memory:
            dst = REPO_ROOT / 'memory'
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(src / 'memory', dst)
        if restore_vector:
            dst = REPO_ROOT / 'vector_store'
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(src / 'vector_store', dst)
        return True
    except Exception as e:
        logger.exception('restore failed: {}', e)
        return False
