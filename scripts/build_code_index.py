"""Build a semantic code index for the repository.

Usage:
  python -m scripts.build_code_index

Outputs:
  - vector_store/code_index/code.index  (FAISS index)
  - vector_store/code_index/metadata.jsonl  (metadata per vector)

Search helper:
  from scripts.build_code_index import search_code
  results = search_code('parse order book', k=5)
"""
from pathlib import Path
import os
import ast
import json
from collections import defaultdict

EXCLUDE_DIRS = {'.venv', '__pycache__', 'vector_store'}
REPO_ROOT = Path(__file__).resolve().parents[1]
CODE_INDEX_DIR = REPO_ROOT / 'vector_store' / 'code_index'
CHUNK_SIZE = 200
CHUNK_OVERLAP = 50


def discover_py_files(root: Path):
    for dirpath, dirnames, filenames in os.walk(root):
        # filter out excluded directories
        parts = set(os.path.normpath(dirpath).split(os.path.sep))
        if parts & EXCLUDE_DIRS:
            continue
        for f in filenames:
            if f.endswith('.py'):
                yield Path(dirpath) / f


def extract_symbols_and_chunks(path: Path):
    """Return list of (text_chunk, metadata) for the given python file."""
    source = path.read_text(encoding='utf-8', errors='ignore')
    try:
        tree = ast.parse(source)
    except Exception:
        return []
    lines = source.splitlines()

    chunks = []

    # find functions and classes
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            start = getattr(node, 'lineno', 1) - 1
            end = getattr(node, 'end_lineno', start + 1)
            # clamp
            start = max(0, start - 1)
            end = min(len(lines), end)
            text = '\n'.join(lines[start:end]).strip()
            if text:
                meta = {
                    'file_path': str(path.relative_to(REPO_ROOT)),
                    'module': str(path.relative_to(REPO_ROOT)).replace(os.sep, '.') ,
                    'symbol': getattr(node, 'name', None),
                    'type': node.__class__.__name__,
                    'start_line': start+1,
                    'end_line': end,
                }
                chunks.append((text, meta))

    # if no symbols or to cover rest of file, chunk by lines
    if not chunks:
        i = 0
        while i < len(lines):
            j = min(i + CHUNK_SIZE, len(lines))
            piece = '\n'.join(lines[i:j]).strip()
            if piece:
                meta = {
                    'file_path': str(path.relative_to(REPO_ROOT)),
                    'module': str(path.relative_to(REPO_ROOT)).replace(os.sep, '.'),
                    'symbol': None,
                    'type': 'chunk',
                    'start_line': i+1,
                    'end_line': j,
                }
                chunks.append((piece, meta))
            i = j - CHUNK_OVERLAP
            if i <= 0:
                i = j
    return chunks


def ensure_index_dir():
    CODE_INDEX_DIR.mkdir(parents=True, exist_ok=True)


def build_index(model_name='all-MiniLM-L6-v2'):
    ensure_index_dir()
    files_indexed = 0
    items = []  # (text, metadata)
    for p in discover_py_files(REPO_ROOT):
        files_indexed += 1
        items.extend(extract_symbols_and_chunks(p))

    if not items:
        print('No Python files found to index.')
        return None

    texts = [t for t, _ in items]
    metas = [m for _, m in items]

    # lazy import heavy libs
    from sentence_transformers import SentenceTransformer
    import numpy as np
    import faiss

    model = SentenceTransformer(model_name)
    embeddings = model.encode(texts, show_progress_bar=True, convert_to_numpy=True)
    # ensure float32
    if embeddings.dtype != np.float32:
        embeddings = embeddings.astype('float32')

    dim = embeddings.shape[1]
    index = faiss.IndexFlatL2(dim)
    index.add(embeddings)

    # save index
    index_path = CODE_INDEX_DIR / 'code.index'
    faiss.write_index(index, str(index_path))

    # save metadata aligned with vectors
    meta_path = CODE_INDEX_DIR / 'metadata.jsonl'
    with meta_path.open('w', encoding='utf-8') as fh:
        for m in metas:
            fh.write(json.dumps(m, ensure_ascii=False) + '\n')

    print(f'Indexed {len(texts)} chunks from {files_indexed} files.')
    print('Index saved to', index_path)
    print('Metadata saved to', meta_path)
    return {
        'index_path': str(index_path),
        'meta_path': str(meta_path),
        'items_indexed': len(texts),
        'files_indexed': files_indexed,
        'model': model_name,
        'code_index_dir': str(CODE_INDEX_DIR),
    }


def search_code(query, k=5, model_name='all-MiniLM-L6-v2'):
    ensure_index_dir()
    from sentence_transformers import SentenceTransformer
    import numpy as np
    import faiss

    index_path = CODE_INDEX_DIR / 'code.index'
    meta_path = CODE_INDEX_DIR / 'metadata.jsonl'
    if not index_path.exists() or not meta_path.exists():
        raise FileNotFoundError('Index or metadata not found; run build first.')

    index = faiss.read_index(str(index_path))
    model = SentenceTransformer(model_name)
    q_emb = model.encode([query], convert_to_numpy=True)
    if q_emb.dtype != np.float32:
        q_emb = q_emb.astype('float32')
    D, I = index.search(q_emb, k)
    results = []
    # read metadata lines
    metas = [json.loads(l) for l in Path(meta_path).read_text(encoding='utf-8').splitlines()]
    for score, idx in zip(D[0], I[0]):
        if idx < 0 or idx >= len(metas):
            continue
        m = metas[idx].copy()
        m['score'] = float(score)
        results.append(m)
    return results


if __name__ == '__main__':
    out = build_index()
    if out:
        print(json.dumps(out, indent=2))
