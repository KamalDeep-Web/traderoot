"""Lightweight code reuse analyzer
Usage: run `python scripts/code_reuse_analyzer.py` from repository root.
Generates `REUSABILITY_REPORT.md` in the repository root.
"""
import ast
import os
from collections import defaultdict

EXCLUDE_DIRS = {'.venv', '__pycache__', 'vector_store'}
ROOT = os.path.dirname(os.path.dirname(__file__))


def is_python_file(path):
    return path.endswith('.py')


def discover_py_files(root):
    for dirpath, dirnames, filenames in os.walk(root):
        # skip excluded dirs
        parts = set(os.path.normpath(dirpath).split(os.path.sep))
        if parts & EXCLUDE_DIRS:
            continue
        for f in filenames:
            if is_python_file(f):
                yield os.path.join(dirpath, f)


def analyze_file(path):
    with open(path, 'r', encoding='utf-8') as fh:
        try:
            tree = ast.parse(fh.read(), filename=path)
        except Exception:
            return None
    imports = set()
    functions = []
    classes = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for n in node.names:
                imports.add(n.name.split('.')[0])
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imports.add(node.module.split('.')[0])
        elif isinstance(node, ast.FunctionDef):
            functions.append((node.name, node.lineno))
        elif isinstance(node, ast.ClassDef):
            classes.append((node.name, node.lineno))
    return {
        'path': path,
        'imports': sorted(imports),
        'functions': functions,
        'classes': classes,
    }


def short_module_name(path, root):
    rel = os.path.relpath(path, root)
    return rel.replace(os.path.sep, '.')


def build_report(root):
    files = list(discover_py_files(root))
    modules = {}
    dep_graph = defaultdict(set)
    all_functions = []
    all_classes = []

    for f in files:
        res = analyze_file(f)
        if not res:
            continue
        mod = short_module_name(f, root)
        modules[mod] = res
        for imp in res['imports']:
            dep_graph[mod].add(imp)
        for fn, ln in res['functions']:
            all_functions.append((mod, fn, ln))
        for cl, ln in res['classes']:
            all_classes.append((mod, cl, ln))

    # simple heuristics for reusable modules: modules with >1 function and low external deps
    candidates = []
    for mod, meta in modules.items():
        num_funcs = len(meta['functions'])
        num_deps = len([d for d in dep_graph[mod] if d not in modules])
        if num_funcs >= 1 and num_deps <= 2:
            candidates.append(mod)

    report_lines = []
    report_lines.append('# Reusability Analysis Report')
    report_lines.append('')
    report_lines.append('## Detected modules')
    for mod in sorted(modules):
        report_lines.append(f'- {mod} ({modules[mod]["path"]})')
    report_lines.append('')
    report_lines.append('## Detected functions')
    for mod, fn, ln in sorted(all_functions):
        report_lines.append(f'- {mod}: `{fn}` (line {ln})')
    report_lines.append('')
    report_lines.append('## Detected classes')
    for mod, cl, ln in sorted(all_classes):
        report_lines.append(f'- {mod}: `{cl}` (line {ln})')
    report_lines.append('')
    report_lines.append('## Dependency graph (module -> external deps)')
    for mod in sorted(dep_graph):
        deps = sorted(dep_graph[mod])
        report_lines.append(f'- {mod}: {deps}')
    report_lines.append('')
    report_lines.append('## Potential reusable utilities (heuristic)')
    for c in sorted(candidates):
        report_lines.append(f'- {c}')
    report_lines.append('')
    report_lines.append('## Modules suitable for `shared_lib`')
    report_lines.append('Describe candidates here; run the analyzer to populate real data.')

    out_path = os.path.join(root, 'REUSABILITY_REPORT.md')
    with open(out_path, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(report_lines))
    return out_path


if __name__ == '__main__':
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    print('Scanning repository for Python modules...')
    out = build_report(repo_root)
    print('Report written to', out)
