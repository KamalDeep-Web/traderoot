"""Context builder: constructs runtime context from project structure, memory, and env vars."""
from pathlib import Path
import os
from .memory_manager import load_json, list_memory_files, get_memory_path

REPO_ROOT = Path(__file__).resolve().parents[1]
EXCLUDE_DIRS = {'.venv', '__pycache__', 'vector_store'}


def _list_top_level_dirs(root: Path):
    items = []
    for p in root.iterdir():
        if p.is_dir() and p.name not in EXCLUDE_DIRS:
            items.append(p.name)
    return sorted(items)


def build_context():
    """Return a dict containing project structure, memory snapshots, and env vars."""
    context = {}
    # project structure
    context['project_structure'] = _list_top_level_dirs(REPO_ROOT)

    # memory snapshots
    memory_files = list_memory_files()
    memory = {}
    for mf in memory_files:
        content = load_json(mf, default=None)
        memory[mf] = content
    context['memory'] = memory

    # environment (shallow copy) - include only vars that look relevant or fall back to full snapshot
    keys_of_interest = [k for k in os.environ.keys() if k.startswith(('SMARTAPI', 'OPENAI', 'AWS', 'AZURE', 'GCP'))]
    if keys_of_interest:
        env = {k: os.environ.get(k) for k in keys_of_interest}
    else:
        env = {k: os.environ.get(k) for k in list(os.environ)[:50]}
    context['env'] = env

    return context


if __name__ == '__main__':
    import json
    print('Building runtime context...')
    ctx = build_context()
    print(json.dumps(ctx, indent=2))
