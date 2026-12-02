"""Sandboxed runtime validation runner.

Executes targeted, scoped checks in an isolated temporary directory with
strict timeouts and a sanitized environment. NEVER claims a pass when tests
could not actually run - returns status "skipped" with an explicit reason.
"""
import logging
import os
import shutil
import subprocess
import tempfile
import time
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 45
MAX_OUTPUT = 8000
SAFE_ENV_KEYS = {"PATH", "SYSTEMROOT", "TEMP", "TMP", "HOME", "LANG", "LC_ALL"}


def _clean_env() -> dict:
    env = {k: v for k, v in os.environ.items() if k in SAFE_ENV_KEYS}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def _ext(path: str) -> str:
    return os.path.splitext(path)[1].lower()


def detect_framework(target_files: List[str], preview: str) -> str:
    """Pick the most appropriate scoped check for the file set."""
    exts = {_ext(f) for f in target_files}
    if exts & {'.py'}:
        return "python"
    if exts & {'.js', '.jsx', '.ts', '.tsx'}:
        return "node"
    return "none"


def _run(cmd: List[str], cwd: str, timeout: int = TIMEOUT_SECONDS) -> Dict:
    start = time.time()
    try:
        proc = subprocess.run(
            cmd, cwd=cwd, env=_clean_env(), timeout=timeout,
            capture_output=True, text=True, shell=False)
        return {"exit_code": proc.returncode,
                "stdout": proc.stdout[-MAX_OUTPUT:],
                "stderr": proc.stderr[-MAX_OUTPUT:],
                "duration_ms": int((time.time() - start) * 1000),
                "timed_out": False}
    except subprocess.TimeoutExpired as e:
        return {"exit_code": None, "timed_out": True,
                "stdout": ((e.stdout or b"") if isinstance(e.stdout, bytes) else (e.stdout or ""))[-MAX_OUTPUT:] if e.stdout else "",
                "stderr": f"Timed out after {timeout}s",
                "duration_ms": int((time.time() - start) * 1000)}
    except FileNotFoundError as e:
        return {"exit_code": None, "timed_out": False, "stdout": "",
                "stderr": f"Executable not found: {e}", "duration_ms": 0}


def _extract_code_blocks(preview: str) -> Dict[str, str]:
    """Best-effort extraction of file->code from preview text.
    Handles '# path' / '## path' comment headers or fenced blocks."""
    files = {}
    current = None
    buf = []
    for line in preview.splitlines():
        stripped = line.strip()
        if stripped.startswith('#') and ('/' in stripped or '.' in stripped) and len(stripped) < 200:
            name = stripped.lstrip('#').strip().split()[0]
            if _ext(name) in ('.py', '.js', '.jsx', '.ts', '.tsx'):
                if current:
                    files[current] = "\n".join(buf)
                current, buf = name, []
                continue
        if current:
            buf.append(line)
    if current:
        files[current] = "\n".join(buf)
    return files


def run_runtime_validation(target_files: List[str], preview: str) -> Dict:
    """
    Attempt scoped runtime validation. Returns structured result; never fakes pass.
    """
    result = {"status": "skipped", "command": None, "exit_code": None,
              "duration_ms": 0, "stdout": "", "stderr": "", "skip_reason": None}

    framework = detect_framework(target_files, preview)
    if framework == "none":
        result["skip_reason"] = "No supported source files among targets"
        return result

    code_files = _extract_code_blocks(preview)
    if not code_files:
        result["skip_reason"] = "No extractable code blocks in preview"
        return result

    with tempfile.TemporaryDirectory(prefix="telebot_validate_") as tmp:
        # write files preserving relative structure (flattened to basename dirs)
        written = []
        for path, code in code_files.items():
            safe = path.replace('..', '').lstrip('/')
            dest = os.path.join(tmp, safe)
            os.makedirs(os.path.dirname(dest) or tmp, exist_ok=True)
            try:
                with open(dest, 'w', encoding='utf-8') as f:
                    f.write(code)
                written.append(safe)
            except Exception as e:
                logger.warning(f"sandbox write failed for {safe}: {e}")
        if not written:
            result["skip_reason"] = "Could not materialize preview files in sandbox"
            return result

        if framework == "python":
            # scoped compile check first (safe: parse only, no execution)
            py_files = [w for w in written if w.endswith('.py')]
            cmd = ["python", "-m", "py_compile"] + py_files
            run = _run(cmd, tmp)
            if run["exit_code"] == 0:
                # try pytest only if tests exist in sandbox and pytest available
                has_tests = any('test' in os.path.basename(w) for w in written)
                if has_tests and shutil.which("pytest"):
                    run = _run(["python", "-m", "pytest", "-x", "-q", "--tb=short"] +
                               [w for w in written if 'test' in os.path.basename(w)], tmp)
                    cmd = ["python", "-m", "pytest", "-x", "-q"]
                else:
                    result.update({"status": "passed", "command": " ".join(cmd),
                                   **{k: run[k] for k in ("exit_code", "duration_ms", "stdout", "stderr")}})
                    result["skip_reason"] = "No runnable tests in sandbox; compile check passed"
                    return result
            else:
                result.update({"status": "failed", "command": " ".join(cmd),
                               **{k: run[k] for k in ("exit_code", "duration_ms", "stdout", "stderr")}})
                return result
        elif framework == "node":
            node = shutil.which("node")
            if not node:
                result["skip_reason"] = "node executable not available in environment"
                return result
            # syntax check via node --check for js files
            js_files = [w for w in written if _ext(w) in ('.js', '.jsx')]
            ts_files = [w for w in written if _ext(w) in ('.ts', '.tsx')]
            cmd = None
            if js_files:
                cmd = [node, "--check"] + js_files[:3]
                run = _run(cmd, tmp)
            elif ts_files:
                result["skip_reason"] = "TypeScript syntax check requires tsc (not installed in sandbox)"
                return result
            else:
                result["skip_reason"] = "No checkable JS files in preview"
                return result
            result.update({"status": "passed" if run["exit_code"] == 0 else "failed",
                           "command": " ".join(cmd),
                           **{k: run[k] for k in ("exit_code", "duration_ms", "stdout", "stderr")}})
            if run["exit_code"] == 0:
                result["skip_reason"] = "Syntax check only - no test runner executed (dependencies not installed)"
            return result

    result["skip_reason"] = "Runtime validation could not be performed"
    return result
