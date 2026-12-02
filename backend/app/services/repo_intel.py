"""
Repository intelligence: static Python dependency graph, technical-debt
scanning, impact analysis, architecture (Mermaid) generation and heuristic
code review. Uses ONLY real parsed source — no invented relationships.
"""
import ast
import re
import logging
from collections import defaultdict, deque
from typing import Optional

from app.services.github import GitHubService

logger = logging.getLogger(__name__)

MAX_FILES = 40          # bound GitHub API usage per analysis
MAX_FILE_BYTES = 200_000
TODO_RE = re.compile(r"#\s*(TODO|FIXME|XXX|HACK)\b(.*)", re.IGNORECASE)


def _module_name(path: str) -> str:
    """repo/path/to/mod.py -> path.to.mod (package-ish module name)."""
    p = path[:-3] if path.endswith(".py") else path
    return p.replace("/", ".")


def parse_python_imports(source: str, own_module: str) -> list:
    """Return imported module names (absolute + relative-resolved) via AST."""
    deps = []
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return deps
    pkg = own_module.split(".")[:-1]  # file module -> its package parts
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                deps.append(a.name)
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if node.level:
                # relative import: level=1 -> own package, level=2 -> parent, ...
                base = pkg[:max(0, len(pkg) - node.level + 1)]
                mod = ".".join(base + ([mod] if mod else []))
            if mod:
                deps.append(mod)
                for a in node.names:
                    deps.append(f"{mod}.{a.name}")
    return sorted(set(deps))


def scan_python_file(path: str, source: str) -> dict:
    """AST + regex scan of one Python file -> deps, functions, debt findings."""
    findings = []
    deps = parse_python_imports(source, _module_name(path))
    funcs = []
    try:
        tree = ast.parse(source)
    except SyntaxError as e:
        findings.append({"kind": "syntax_error", "severity": "high",
                         "detail": f"SyntaxError line {e.lineno}: {e.msg}", "line": e.lineno})
        tree = None
    classes = []
    if tree:
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                classes.append({"name": node.name, "line": node.lineno})
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                length = (node.end_lineno or node.lineno) - node.lineno + 1
                funcs.append({"name": node.name, "line": node.lineno, "length": length})
                if length > 60:
                    findings.append({"kind": "long_function", "severity": "medium",
                                     "detail": f"Function '{node.name}' is {length} lines", "line": node.lineno})
            elif isinstance(node, ast.ExceptHandler) and node.type is None:
                findings.append({"kind": "bare_except", "severity": "medium",
                                 "detail": "Bare except clause swallows all errors", "line": node.lineno})
    for i, line in enumerate(source.splitlines(), 1):
        m = TODO_RE.search(line)
        if m:
            findings.append({"kind": m.group(1).lower(), "severity": "low",
                             "detail": m.group(2).strip()[:120] or m.group(1), "line": i})
    if len(source.splitlines()) > 800:
        findings.append({"kind": "long_file", "severity": "low",
                         "detail": f"File has {len(source.splitlines())} lines", "line": None})
    return {"deps": deps, "functions": funcs, "classes": classes,
            "findings": findings, "lines": len(source.splitlines())}


def analyze_repository_intel(repo_url: str) -> dict:
    """
    Fetch Python files (bounded) and build: file list, dependency edges,
    cycles, hotspots, isolated files, debt findings, module stats.
    Unsupported languages are reported, not guessed.
    """
    owner, repo = GitHubService.extract_owner_repo_from_url(repo_url)
    tree = GitHubService.get_repository_tree(repo_url, max_items=400)
    paths = []
    def collect(nodes, prefix=""):
        for n in nodes or []:
            name = n.get("name", "")
            path = f"{prefix}/{name}" if prefix else name
            if n.get("type") == "file":
                paths.append(path)
            else:
                collect(n.get("children"), path)
    collect(tree.get("tree") or [])
    py_files = [p for p in paths if p.endswith(".py") and "test" not in p.lower()]
    other_langs = sorted({p.rsplit(".", 1)[-1] for p in paths if "." in p and not p.endswith(".py")})
    scanned, skipped = [], 0
    for p in py_files[:MAX_FILES]:
        try:
            src = GitHubService.get_file_content(owner, repo, p)
            if not src or len(src) > MAX_FILE_BYTES:
                skipped += 1
                continue
            scanned.append((p, scan_python_file(p, src)))
        except Exception as e:
            logger.warning(f"intel fetch failed {p}: {e}")
            skipped += 1
    # build module -> file map and edges; canonicalize src/app/lib prefixes
    # so "src.click.core" also matches dep "click.core"
    def canon(m):
        parts = m.split(".")
        return ".".join(parts[1:]) if parts and parts[0] in ("src", "app", "lib") else m
    mod_to_file = {}
    candidates = {}
    for p, _ in scanned:
        mod = _module_name(p)
        mod_to_file[mod] = p
        candidates.setdefault(mod, p)
        candidates.setdefault(canon(mod), p)
    edges = defaultdict(set)
    file_findings = []
    for path, res in scanned:
        for d in res["deps"]:
            d = d.lstrip(".")
            hit = None
            for cand in (d, canon(d)):
                for known, fp in candidates.items():
                    if known == cand or known.startswith(cand + ".") or cand.startswith(known + "."):
                        hit = fp
                        break
                if hit:
                    break
            if hit and hit != path:
                edges[path].add(hit)
        for f in res["findings"]:
            file_findings.append({"file": path, **f})
    # cycles (DFS, bounded)
    cycles = []
    WHITE, GRAY, BLACK = 0, 1, 2
    color = {p: WHITE for p, _ in scanned}
    def dfs(u, stack):
        color[u] = GRAY
        for v in edges.get(u, ()):
            if color.get(v) == GRAY:
                cycles.append(stack[stack.index(v):] + [v])
            elif color.get(v) == WHITE:
                dfs(v, stack + [v])
        color[u] = BLACK
    for p, _ in scanned:
        if color[p] == WHITE:
            dfs(p, [p])
    cycles = [c for c in cycles if len(c) <= 8][:10]
    # hotspots = in-degree, isolated = no edges either direction
    indeg = defaultdict(int)
    for u, vs in edges.items():
        for v in vs:
            indeg[v] += 1
    all_files = [p for p, _ in scanned]
    connected = set(edges.keys()) | {v for vs in edges.values() for v in vs}
    isolated = [p for p in all_files if p not in connected]
    hotspots = sorted(indeg.items(), key=lambda x: -x[1])[:10]
    return {
        "repo_url": repo_url, "python_files": len(py_files), "scanned": len(scanned),
        "skipped": skipped, "other_languages": other_langs,
        "files": [{"path": p, "lines": r["lines"],
                   "functions": [{"name": f["name"], "line": f["line"]} for f in r["functions"]],
                   "classes": [{"name": c["name"], "line": c["line"]} for c in r.get("classes", [])],
                   "function_count": len(r["functions"])} for p, r in scanned],
        "edges": [{"from": u, "to": v} for u, vs in edges.items() for v in vs],
        "cycles": cycles, "isolated": isolated,
        "hotspots": [{"file": f, "dependents": c} for f, c in hotspots],
        "findings": file_findings,
        "unsupported_note": "Only Python (.py) files are parsed via AST; other languages listed but not analyzed.",
    }


def impact_analysis(intel: dict, target_files: list) -> dict:
    """Given intel payload + changed files, compute reverse-dependency impact."""
    edges = defaultdict(set)
    for e in intel.get("edges", []):
        edges[e["from"]].add(e["to"])
    rev = defaultdict(set)
    for u, vs in edges.items():
        for v in vs:
            rev[v].add(u)
    targets = set(target_files)
    impacted, queue, seen = [], deque(targets), set(targets)
    paths = {}
    while queue:
        cur = queue.popleft()
        for dep in rev.get(cur, ()):
            if dep not in seen:
                seen.add(dep)
                impacted.append(dep)
                paths[dep] = f"{dep} -> {cur}"
                queue.append(dep)
    level = "high" if len(impacted) > 15 else "medium" if impacted else "low"
    return {
        "target_files": list(targets), "direct_dependents": sorted(rev.get(t, set()) for t in targets) and sorted({d for t in targets for d in rev.get(t, ())}),
        "indirect_affected": impacted[:50], "total_affected": len(impacted),
        "impact_level": level,
        "dependency_paths": paths,
        "recommendation": ("Run full test suite and review dependents before commit."
                           if impacted else "No dependent files detected in scanned scope."),
    }


def mermaid_architecture(intel: dict, max_nodes: int = 30) -> str:
    """Generate a Mermaid graph from REAL edges only."""
    lines = ["graph TD"]
    nodes = {e["from"] for e in intel.get("edges", [])} | {e["to"] for e in intel.get("edges", [])}
    for n in sorted(nodes)[:max_nodes]:
        label = n.replace(".", "/")
        lines.append(f'    {n.replace(".", "_")} ["{label}"]')
    for e in intel.get("edges", [])[:120]:
        a, b = e["from"].replace(".", "_"), e["to"].replace(".", "_")
        lines.append(f"    {a} --> {b}")
    if not intel.get("edges"):
        lines.append("    empty[No Python dependencies detected in scanned files]")
    return "\n".join(lines)


def static_review(intel: dict, target_files: list = None) -> dict:
    """
    Heuristic static review — NOT an AI model. Findings are deterministic
    AST/regex checks, clearly labelled as static analysis.
    """
    findings = []
    wanted = set(target_files or [])
    for f in intel.get("findings", []):
        if wanted and f["file"] not in wanted:
            continue
        sev = {"syntax_error": "critical", "bare_except": "warning",
               "long_function": "warning", "long_file": "info"}.get(f["kind"], "info")
        findings.append({"severity": sev, "file": f["file"], "line": f.get("line"),
                         "kind": f["kind"], "detail": f["detail"],
                         "source": "static_analysis"})
    score = max(0, 100 - sum({"critical": 25, "warning": 8, "info": 2}.get(f["severity"], 0) for f in findings))
    return {"review_type": "static_analysis", "score": score, "findings": findings[:100],
            "note": "Deterministic static checks only — not an AI or security certification."}


def dependency_path(intel: dict, source: str, target: str, max_depth: int = 6) -> Optional[list]:
    """BFS shortest dependency path source -> ... -> target (file-level edges)."""
    adj = {}
    for e in intel.get("edges", []):
        adj.setdefault(e["from"], []).append(e["to"])
    if source == target:
        return [source]
    queue, seen, parent = deque([source]), {source}, {source: None}
    while queue:
        cur = queue.popleft()
        depth = 0
        node = cur
        while parent.get(node) is not None:
            node = parent[node]
            depth += 1
        if depth >= max_depth:
            continue
        for nxt in adj.get(cur, []):
            if nxt == target:
                path = [nxt]
                n = cur
                while n is not None:
                    path.append(n)
                    n = parent[n]
                return list(reversed(path))
            if nxt not in seen:
                seen.add(nxt)
                parent[nxt] = cur
                queue.append(nxt)
    return None


def graph_payload(intel: dict, highlight_files: Optional[list] = None) -> dict:
    """Frontend-ready nodes/edges; highlight_files marks impacted nodes."""
    hl = set(highlight_files or [])
    nodes = {}
    for f in intel.get("files", []):
        p = f["path"]
        nodes[p] = {"id": p, "label": p.split("/")[-1], "path": p,
                    "lines": f.get("lines", 0), "functions": f.get("function_count", 0),
                    "highlighted": p in hl,
                    "is_hotspot": any(h["file"] == p for h in intel.get("hotspots", [])),
                    "is_isolated": p in set(intel.get("isolated", []))}
    edges = [{"from": e["from"], "to": e["to"]} for e in intel.get("edges", [])]
    return {"nodes": list(nodes.values()), "edges": edges,
            "cycles": intel.get("cycles", []), "isolated": intel.get("isolated", [])}
