"""Deterministic blast-radius & risk analyzer.

Computes static, explainable risk signals for candidate target files:
- downstream importer count (blast radius) via the import graph
- protected-path detection (core subsystems)
- exported signature changes (when before/after contents are provided)
"""
import ast
import logging
import re
from typing import Dict, List, Optional

from app.services import import_graph

logger = logging.getLogger(__name__)

# Protected path fragments - core subsystems that require explicit authorization
PROTECTED_FRAGMENTS = (
    'reconciler/', 'scheduler/', 'render', 'engine/', 'core/',
    '__init__.py', 'api/', 'public/', 'exports/', 'index.ts', 'index.js',
)

RISK_WEIGHTS = {'low': 0, 'medium': 1, 'high': 2}


def _is_protected(path: str) -> bool:
    p = path.lower()
    return any(frag in p for frag in PROTECTED_FRAGMENTS)


def _exported_signatures(content: str, path: str) -> Optional[set]:
    """Extract top-level exported def/class signatures. Python only; None if unsupported."""
    if not path.endswith('.py'):
        return None
    try:
        tree = ast.parse(content)
    except SyntaxError:
        return None
    sigs = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if not node.name.startswith('_'):
                args = getattr(node, 'args', None)
                nargs = len(args.args) if args else 0
                sigs.add(f"{type(node).__name__}:{node.name}({nargs} args)")
    return sigs


def analyze_blast_radius(target_files: List[str], file_contents: Dict[str, str],
                         repo_source_paths: Optional[List[str]] = None) -> Dict:
    """
    Analyze candidate target files.

    file_contents: {path: content} - the files actually fetched for the AI.
    repo_source_paths: all source paths in repo (optional; falls back to file_contents keys).
    """
    repo_files = set(repo_source_paths or list(file_contents.keys()))
    graph = import_graph.build_import_graph(file_contents)
    resolved = import_graph.resolve_graph(graph, repo_files)

    # reverse map: file -> files that import it
    imported_by: Dict[str, List[str]] = {}
    for src, dsts in resolved.items():
        for d in dsts:
            imported_by.setdefault(d, []).append(src)

    per_file = []
    max_importers = 0
    protected_hit = []
    for f in target_files:
        importers = sorted(set(imported_by.get(f, [])))
        # count only resolved local importers we know about
        count = len(importers)
        max_importers = max(max_importers, count)
        prot = _is_protected(f)
        if prot:
            protected_hit.append(f)
        per_file.append({
            'file': f,
            'downstream_importers': count,
            'importers': importers[:10],
            'protected_path': prot,
        })

    if max_importers >= 8:
        radius = 'high'
    elif max_importers >= 3:
        radius = 'medium'
    else:
        radius = 'low'

    return {
        'blast_radius': radius,
        'max_downstream_importers': max_importers,
        'per_file': per_file,
        'protected_paths_touched': protected_hit,
        'protected_paths_detected': bool(protected_hit),
        'requires_authorization': bool(protected_hit),
        'note': 'Importer counts reflect only files scanned in this session, not the full repo graph.',
    }


def detect_signature_changes(before: Dict[str, str], after: Dict[str, str]) -> Dict:
    """Compare exported signatures before/after modification. Python files only."""
    changed = []
    for path, new_content in after.items():
        old_content = before.get(path)
        if old_content is None:
            continue
        old_sigs = _exported_signatures(old_content, path)
        new_sigs = _exported_signatures(new_content, path)
        if old_sigs is None or new_sigs is None:
            continue
        removed = old_sigs - new_sigs
        added = new_sigs - old_sigs
        if removed or added:
            changed.append({
                'file': path,
                'removed_signatures': sorted(removed),
                'added_signatures': sorted(added),
            })
    return {'signature_changes': changed, 'has_breaking_changes': bool(changed)}
