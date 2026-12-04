"""Change Impact Analysis Engine.

Builds on symbol_analyzer + import_graph to identify which repository
components may be affected by a proposed modification. Static analysis
only - never executes code, never claims complete coverage.
"""
import logging
import os
import re
from typing import Dict, List, Optional, Set, Tuple

from app.services import symbol_analyzer, import_graph

logger = logging.getLogger(__name__)

MAX_FILES = 40
MAX_DEPTH = 3


def _module_stem(path: str) -> str:
    return os.path.splitext(os.path.basename(path))[0]


def _test_candidates_for(source_path: str, all_paths: List[str]) -> List[str]:
    """Find test files plausibly covering a source file by naming conventions."""
    stem = _module_stem(source_path)
    base_dir = os.path.dirname(source_path)
    candidates = []
    patterns = [
        f"test_{stem}.py", f"{stem}_test.py", f"test_{stem}.js", f"{stem}.test.js",
        f"{stem}.test.ts", f"{stem}.spec.ts", f"{stem}.spec.js",
    ]
    for tp in all_paths:
        tbase = os.path.basename(tp).lower()
        if any(p.lower() in tbase for p in patterns) or (stem.lower() in tbase and 'test' in tp.lower()):
            candidates.append(tp)
    # also tests/ dirs mirroring source structure
    for tp in all_paths:
        tl = tp.lower()
        if ('test' in tl or 'spec' in tl) and stem.lower() in tl:
            if tp not in candidates:
                candidates.append(tp)
    return sorted(set(candidates))[:8]


def analyze_impact(modified_files: List[str], file_contents: Dict[str, str],
                   modified_symbols: Optional[Dict[str, List[str]]] = None,
                   all_repo_paths: Optional[List[str]] = None,
                   depth_limit: int = MAX_DEPTH) -> Dict:
    """
    Analyze impact of modifying `modified_files`.

    modified_symbols: {file: [symbol names]} - optional; extracted from AST if omitted.
    all_repo_paths: full repo path list for test discovery + neighbor context.
    """
    repo_paths = list(all_repo_paths or file_contents.keys())
    # bound analysis
    files_to_scan = [f for f in file_contents.keys() if f.endswith('.py')][:MAX_FILES]
    index = symbol_analyzer.build_symbol_index({f: file_contents[f] for f in files_to_scan})
    rel = symbol_analyzer.resolve_relationships(index, repo_paths)
    # import graph over scanned contents
    graph = import_graph.build_import_graph({f: c for f, c in file_contents.items() if f.endswith(('.py', '.js', '.ts', '.jsx', '.tsx'))})
    resolved = import_graph.resolve_graph(graph, set(repo_paths))
    reverse: Dict[str, List[str]] = {}
    for src, dsts in resolved.items():
        for d in dsts:
            reverse.setdefault(d, []).append(src)

    modified_set = set(modified_files)
    direct_files, indirect_files, test_cands, unresolved = set(), set(), set(), []
    direct_syms, affected_syms = set(), set()

    # extract modified symbols if not provided
    if modified_symbols is None:
        modified_symbols = {}
        for f in modified_files:
            ana = index.get(f)
            if ana:
                names = []
                for s in ana.get("symbols", []):
                    if s["kind"] == "class":
                        names.append(s["name"])
                        names += [m["name"] for m in s.get("methods", [])]
                    else:
                        names.append(s["name"])
                modified_symbols[f] = names

    all_mod_syms = {s for v in modified_symbols.values() for s in v}

    # A. direct impact
    for path, ana in index.items():
        if path in modified_set:
            continue
        r = rel.get(path, {})
        # calls modified symbols
        hits = [c for c in r.get("calls_to_local", []) + r.get("calls_to_imports", []) if c in all_mod_syms]
        # inherits modified class
        inh = [i for i in r.get("inherits", []) if i["base"] in all_mod_syms or any(i["base"] == s for s in all_mod_syms)]
        # imports modified file module
        imports_mod = _module_stem(path) in {_module_stem(m) for m in modified_set} or \
                      any(_module_stem(m) in str(imp) for imp in ana.get("imports", []) for m in modified_set)
        if hits or inh or imports_mod:
            direct_files.add(path)
            affected_syms.update(hits)
            for i in inh:
                affected_syms.add(i["class"])

    # files importing modified modules (import graph)
    for mf in modified_set:
        stem = _module_stem(mf)
        for importer in reverse.get(mf, []):
            if importer not in modified_set:
                direct_files.add(importer)
        # also match by module stem for python `import x` style
        for src, dsts in resolved.items():
            if src in modified_set:
                continue
            if any(_module_stem(d) == stem or d == mf for d in dsts):
                direct_files.add(src)

    # B. indirect impact: dependents of direct files (depth-limited BFS)
    frontier = set(direct_files)
    seen = set(modified_set) | direct_files
    for _ in range(depth_limit):
        nxt = set()
        for f in frontier:
            for imp in reverse.get(f, []):
                if imp not in seen:
                    nxt.add(imp)
            # symbol-level: files calling symbols defined in f
            for other, r2 in rel.items():
                if other in seen:
                    continue
                other_syms = {s["name"] for s in index.get(other, {}).get("symbols", [])}
                f_syms = {s["name"] for s in index.get(f, {}).get("symbols", [])}
                if other_syms & f_syms:
                    nxt.add(other)
        indirect_files |= nxt
        seen |= nxt
        frontier = nxt
        if not frontier:
            break
    indirect_files -= direct_files
    indirect_files = {f for f in indirect_files if f not in modified_set}

    # unresolved: import specifiers that didn't resolve
    for path, ana in index.items():
        r = rel.get(path, {})
        for u in r.get("unresolved_calls", [])[:10]:
            unresolved.append({"file": path, "symbol": u, "reason": "unresolved static reference"})

    # C. test discovery
    for mf in modified_files:
        test_cands.update(_test_candidates_for(mf, repo_paths))
    # tests importing modified modules
    for tp in repo_paths:
        tl = tp.lower()
        if 'test' in tl or 'spec' in tl:
            for mf in modified_set:
                if _module_stem(mf).lower() in tl:
                    test_cands.add(tp)
    test_cands = {t for t in test_cands if t not in modified_set}

    # impact level: transparent rules
    n_direct, n_indirect = len(direct_files), len(indirect_files)
    has_protected = any(any(p in f.lower() for p in ('reconciler', 'scheduler', 'core/', 'api/', '__init__.py'))
                        for f in modified_set | direct_files)
    if has_protected or n_direct >= 6 or n_indirect >= 10:
        level = "HIGH"
    elif n_direct >= 2 or n_indirect >= 3 or test_cands:
        level = "MEDIUM"
    else:
        level = "LOW"

    return {
        "modified_files": sorted(modified_set),
        "modified_symbols": {k: sorted(v) for k, v in modified_symbols.items()},
        "directly_affected_files": sorted(direct_files),
        "directly_affected_symbols": sorted(affected_syms)[:30],
        "indirectly_affected_files": sorted(indirect_files)[:30],
        "candidate_test_files": sorted(test_cands)[:15],
        "unresolved_relationships": unresolved[:20],
        "impact_level": level,
        "counts": {"direct": n_direct, "indirect": n_indirect, "test_candidates": len(test_cands)},
        "limitations": [
            "Static analysis only - dynamic dispatch, reflection and runtime imports unresolved",
            "Test associations are candidates by naming convention, not confirmed coverage",
            f"Analysis bounded to {MAX_FILES} files, depth {depth_limit}",
        ],
    }
