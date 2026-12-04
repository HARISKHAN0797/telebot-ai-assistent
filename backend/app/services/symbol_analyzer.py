"""Symbol-level code understanding via Python's built-in ast module.

Extracts functions, classes, methods, signatures, decorators, imports and
statically-resolvable call/reference relationships WITHOUT executing code.
Dynamic dispatch, reflection and runtime-generated calls cannot be resolved.
"""
import ast
import logging
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

MAX_NODES = 5000  # bound AST processing


def _sig(node) -> str:
    """Compact signature string for a function/def node."""
    args = node.args
    parts = [a.arg for a in args.posonlyargs + args.args]
    if args.vararg:
        parts.append("*" + args.vararg.arg)
    parts += [a.arg for a in args.kwonlyargs]
    if args.kwarg:
        parts.append("**" + args.kwarg.arg)
    return f"{node.name}({', '.join(parts)})"


def _decorators(node) -> List[str]:
    out = []
    for d in node.decorator_list:
        try:
            out.append(ast.unparse(d)[:80])
        except Exception:
            out.append("<decorator>")
    return out


def _imports(tree: ast.AST) -> List[str]:
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            for a in node.names:
                out.append(f"{mod}.{a.name}" if mod else a.name)
    return sorted(set(out))


def _calls_in(node: ast.AST) -> List[str]:
    """Collect simple call names within a function/method body."""
    names = []
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call):
            f = sub.func
            if isinstance(f, ast.Name):
                names.append(f.id)
            elif isinstance(f, ast.Attribute):
                names.append(f.attr)
    return sorted(set(names))


def analyze_python_source(source: str, path: str = "") -> Dict:
    """Extract symbol table from Python source. Returns {} on syntax error."""
    try:
        tree = ast.parse(source)
    except SyntaxError as e:
        logger.warning(f"symbol analysis skipped for {path}: syntax error line {e.lineno}")
        return {"error": f"syntax error at line {e.lineno}", "symbols": []}
    except Exception as e:
        logger.warning(f"symbol analysis failed for {path}: {e}")
        return {"error": str(e)[:100], "symbols": []}

    if sum(1 for _ in ast.walk(tree)) > MAX_NODES:
        logger.warning(f"symbol analysis skipped for {path}: exceeds node budget")
        return {"error": "file too large for symbol analysis", "symbols": []}

    symbols = []

    def visit_body(body, owner=None, depth=0):
        if depth > 3:
            return
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                sym = {
                    "kind": "async_function" if isinstance(node, ast.AsyncFunctionDef) else "function",
                    "name": node.name, "signature": _sig(node),
                    "line_start": node.lineno, "line_end": getattr(node, "end_lineno", node.lineno),
                    "decorators": _decorators(node), "owner": owner,
                    "calls": _calls_in(node), "nested": depth > 0,
                }
                symbols.append(sym)
                visit_body(node.body, owner=node.name, depth=depth + 1)
            elif isinstance(node, ast.ClassDef):
                bases = []
                for b in node.bases:
                    try:
                        bases.append(ast.unparse(b)[:60])
                    except Exception:
                        bases.append("<base>")
                sym = {
                    "kind": "class", "name": node.name,
                    "bases": bases, "decorators": _decorators(node),
                    "line_start": node.lineno, "line_end": getattr(node, "end_lineno", node.lineno),
                    "methods": [],
                }
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        sym["methods"].append({
                            "kind": "async_method" if isinstance(item, ast.AsyncFunctionDef) else "method",
                            "name": item.name, "signature": _sig(item),
                            "line_start": item.lineno, "line_end": getattr(item, "end_lineno", item.lineno),
                            "decorators": _decorators(item), "calls": _calls_in(item),
                        })
                symbols.append(sym)
                # nested classes/functions inside class body handled via methods only

    visit_body(tree.body)
    return {"error": None, "symbols": symbols, "imports": _imports(tree)}


def build_symbol_index(file_contents: Dict[str, str]) -> Dict[str, Dict]:
    """Analyze all python files; return {path: analysis}."""
    index = {}
    for path, content in file_contents.items():
        if path.endswith(".py"):
            index[path] = analyze_python_source(content, path)
    return index


def resolve_relationships(index: Dict[str, Dict], repo_paths: Optional[List[str]] = None) -> Dict:
    """
    Statically resolvable relationships:
    - function/method calls to names defined in the same file or imported symbols
    - class inheritance where base name matches a class in the same repo set
    Returns per-file relationship summary. Does NOT claim full call-graph accuracy.
    """
    # collect all defined symbol names across analyzed files
    defined = {}  # name -> [paths]
    for path, ana in index.items():
        for sym in ana.get("symbols", []):
            if sym["kind"] in ("function", "async_function"):
                defined.setdefault(sym["name"], []).append(path)
            elif sym["kind"] == "class":
                defined.setdefault(sym["name"], []).append(path)
                for m in sym.get("methods", []):
                    defined.setdefault(m["name"], []).append(path)

    rel = {}
    for path, ana in index.items():
        file_syms = {s["name"] for s in ana.get("symbols", []) if s["kind"] != "class"}
        file_syms |= {m["name"] for s in ana.get("symbols", []) if s["kind"] == "class" for m in s.get("methods", [])}
        file_syms |= {s["name"] for s in ana.get("symbols", []) if s["kind"] == "class"}
        imports = set(ana.get("imports", []))
        calls_to_defined, calls_to_imports, unresolved = [], [], []
        for sym in ana.get("symbols", []):
            call_list = sym.get("calls", [])
            if sym["kind"] == "class":
                for m in sym.get("methods", []):
                    call_list = call_list + m.get("calls", [])
            for c in set(call_list):
                if c in file_syms:
                    calls_to_defined.append(c)
                elif c in imports or any(c in i for i in imports):
                    calls_to_imports.append(c)
                elif c in defined:
                    calls_to_defined.append(c)
                else:
                    unresolved.append(c)
        # class inheritance resolved to repo classes
        inherits = []
        for sym in ana.get("symbols", []):
            if sym["kind"] == "class":
                for b in sym.get("bases", []):
                    bname = b.split(".")[-1].split("(")[0].strip()
                    if bname in defined:
                        inherits.append({"class": sym["name"], "base": bname,
                                         "base_files": defined[bname][:3]})
        rel[path] = {
            "calls_to_local": sorted(set(calls_to_defined)),
            "calls_to_imports": sorted(set(calls_to_imports)),
            "unresolved_calls": sorted(set(unresolved))[:20],
            "inherits": inherits,
        }
    return rel


def compact_symbol_context(analysis: Dict, max_symbols: int = 12) -> str:
    """Compact text block for AI prompt injection."""
    if not analysis or analysis.get("error"):
        return ""
    lines = []
    syms = analysis.get("symbols", [])[:max_symbols]
    for s in syms:
        if s["kind"] == "class":
            bases = f" < {', '.join(s['bases'])}" if s.get("bases") else ""
            lines.append(f"class {s['name']}{bases} (L{s['line_start']}-{s['line_end']})")
            for m in s.get("methods", [])[:8]:
                lines.append(f"  {m['signature']} (L{m['line_start']})")
        else:
            prefix = "async " if "async" in s["kind"] else ""
            dec = f" [{'@' + ',@'.join(s['decorators'][:2])}]" if s.get("decorators") else ""
            lines.append(f"{prefix}{s['signature']} (L{s['line_start']}-{s['line_end']}){dec}")
    if analysis.get("imports"):
        lines.append("imports: " + ", ".join(analysis["imports"][:12]))
    return "\n".join(lines)
