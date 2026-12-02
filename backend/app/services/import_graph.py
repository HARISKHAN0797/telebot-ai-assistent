"""Import relationship analyzer - resolves local file imports for Python and
JS/TS without executing code. Used to enrich AI file selection."""
import logging
import os
import re
from typing import Dict, List, Optional, Set, Tuple

logger = logging.getLogger(__name__)

EXCLUDED_DIRS = {'node_modules/', '.git/', 'venv/', 'env/', '__pycache__/', 'dist/', 'build/'}
PY_EXTS = {'.py'}
JS_EXTS = {'.js', '.jsx', '.ts', '.tsx'}
RESOLVE_EXTS = ['.py', '.js', '.jsx', '.ts', '.tsx', '.pyi']
INIT_NAMES = {'__init__.py', '__init__.js', '__init__.ts', 'index.js', 'index.jsx', 'index.ts', 'index.tsx'}

_PY_IMPORT = re.compile(r'^\s*(?:from\s+([\w\.]+)\s+import|import\s+([\w\.]+))', re.M)
_JS_IMPORT = re.compile(r'''(?:import\s+(?:[\w*{}\s,]+\s+from\s+)?|require\s*\(\s*)['"]([^'"]+)['"]''')
_JS_SIDE = re.compile(r'''import\s+['"]([^'"]+)['"]''')


def _norm(path: str) -> str:
    return path.replace('\\', '/').lstrip('./')


def extract_imports(file_path: str, content: str) -> List[str]:
    """Return raw import specifiers found in file content."""
    specs = []
    ext = os.path.splitext(file_path)[1].lower()
    try:
        if ext in PY_EXTS:
            for m in _PY_IMPORT.finditer(content):
                specs.append(m.group(1) or m.group(2))
        elif ext in JS_EXTS:
            for m in _JS_IMPORT.finditer(content):
                specs.append(m.group(1))
            for m in _JS_SIDE.finditer(content):
                specs.append(m.group(1))
    except Exception as e:
        logger.debug(f"import extraction failed for {file_path}: {e}")
    return specs


def _module_to_paths(module: str, base_dir: str, repo_files: Set[str]) -> List[str]:
    """Resolve a python dotted module or JS relative path to repo file paths."""
    results = []
    mod = module.strip()
    if not mod:
        return results
    if mod.startswith('.'):
        # relative import: resolve against base_dir
        parts = base_dir.split('/') if base_dir else []
        dots = 0
        while mod.startswith('.'):
            dots += 1
            mod = mod[1:]
        ups = max(0, dots - 1)  # single dot = current package
        base_parts = parts[:len(parts) - ups] if ups <= len(parts) else []
        cand = '/'.join(base_parts + ([mod.replace('.', '/')] if mod else []))
        # try file and package forms
        for ext in RESOLVE_EXTS:
            p = f"{cand}{ext}"
            if p in repo_files: results.append(p)
        for init in INIT_NAMES:
            p = f"{cand}/{init}"
            if p in repo_files: results.append(p)
        # js index resolution
        for init in ('index.js', 'index.ts', 'index.jsx', 'index.tsx'):
            p = f"{cand}/{init}"
            if p in repo_files: results.append(p)
        return results
    # absolute python module: a.b.c -> a/b/c.py or a/b/c/__init__.py
    rel = mod.replace('.', '/')
    prefixes = ['', base_dir + '/' if base_dir else '']
    for pre in prefixes:
        for ext in ('.py',):
            p = f"{pre}{rel}{ext}"
            if p in repo_files: results.append(p)
        for init in INIT_NAMES:
            p = f"{pre}{rel}/{init}"
            if p in repo_files: results.append(p)
    return results


def _js_to_paths(spec: str, base_dir: str, repo_files: Set[str]) -> List[str]:
    results = []
    if spec.startswith('.'):
        parts = base_dir.split('/') if base_dir else []
        ups = 0
        rest = spec
        while rest.startswith('./') or rest.startswith('../'):
            if rest.startswith('../'):
                ups += 1
                rest = rest[3:]
            else:
                rest = rest[2:]
        base_parts = parts[:len(parts) - ups] if ups <= len(parts) else []
        cand = '/'.join(base_parts + [rest])
        # strip existing extension handling: try as-is, +exts, /index
        candidates = [cand]
        for ext in RESOLVE_EXTS:
            candidates.append(f"{cand}{ext}")
        stem = cand.rsplit('.', 1)[0] if '.' in cand.rsplit('/', 1)[-1] else cand
        for ext in RESOLVE_EXTS:
            candidates.append(f"{stem}{ext}")
        for init in ('index.js', 'index.ts', 'index.jsx', 'index.tsx'):
            candidates.append(f"{cand}/{init}")
            candidates.append(f"{stem}/{init}")
        for c in candidates:
            if c in repo_files:
                results.append(c)
    # non-relative (bare package) imports are external - never resolve
    return results


def build_import_graph(file_contents: Dict[str, str]) -> Dict[str, List[str]]:
    """Map file -> resolved local imports (only files present in file_contents' keyspace
    universe provided separately is handled by caller passing repo_files)."""
    graph = {}
    for path, content in file_contents.items():
        specs = extract_imports(path, content)
        graph[_norm(path)] = specs
    return graph


def resolve_graph(graph: Dict[str, List[str]], repo_files: Set[str]) -> Dict[str, List[str]]:
    """Resolve raw specifiers to repo paths. Returns adjacency both directions helper."""
    resolved: Dict[str, List[str]] = {}
    for path, specs in graph.items():
        base_dir = '/'.join(path.split('/')[:-1])
        ext = os.path.splitext(path)[1].lower()
        targets = []
        for spec in specs:
            if ext in PY_EXTS:
                targets.extend(_module_to_paths(spec, base_dir, repo_files))
            elif ext in JS_EXTS:
                targets.extend(_js_to_paths(spec, base_dir, repo_files))
        resolved[path] = sorted(set(t for t in targets if t != path))
    return resolved


def neighbors(selected: List[str], graph_resolved: Dict[str, List[str]], repo_files: Set[str]) -> Dict[str, List[str]]:
    """Return {imported_by: [...], imports: [...]} for selected files using resolved graph."""
    # build reverse map
    reverse: Dict[str, List[str]] = {}
    for src, dsts in graph_resolved.items():
        for d in dsts:
            reverse.setdefault(d, []).append(src)
    out = {"imports": {}, "imported_by": {}}
    for f in selected:
        out["imports"][f] = graph_resolved.get(f, [])
        out["imported_by"][f] = reverse.get(f, [])
    return out


def expand_selection(selected: List[str], graph_resolved: Dict[str, List[str]],
                     repo_files: Set[str], limit: int = 6) -> Tuple[List[str], List[str]]:
    """Rank neighbors by keyword-relevance of filename to the original selection,
    return (final_selection, excluded_related)."""
    rel = neighbors(selected, graph_resolved, repo_files)
    candidates = []
    seen = set(selected)
    for f in selected:
        for n in rel["imports"][f] + rel["imported_by"][f]:
            if n not in seen and n in repo_files:
                seen.add(n)
                # score: imported_by (dependents) slightly preferred, then imports
                score = 2 if n in rel["imported_by"].get(f, []) else 1
                candidates.append((score, n))
    candidates.sort(key=lambda x: (-x[0], x[1]))
    room = max(0, limit - len(selected))
    chosen = [n for _, n in candidates[:room]]
    excluded = [n for _, n in candidates[room:]]
    return selected + chosen, excluded
