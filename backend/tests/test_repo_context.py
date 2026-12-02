import json, pytest
from app.services import repo_context as rc

PKG = json.dumps({"name":"demo","description":"d","scripts":{"dev":"vite","build":"vite build"},"dependencies":{"react":"^18","vite":"^5"}})
REQ = "flask==3.0\nrequests>=2.0\n# comment\n"

def test_package_json():
    r = rc.parse_package_json(PKG)
    assert r["name"]=="demo" and "dev" in r["scripts"] and "react" in r["dependencies"]

def test_requirements():
    r = rc.parse_requirements_txt(REQ)
    assert "flask" in r["dependencies"] and len(r["dependencies"])==2

def test_malformed_json_safe():
    assert rc.parse_package_json("{bad json") == {}

def test_missing_manifest_returns_empty():
    assert rc.extract_project_info("README.md", "# hi") == {}

def test_metadata_selection_prioritized():
    paths=["src/a.py","README.md","package.json","requirements.txt","docs/x.py","node_modules/y.js"]
    sel=rc.select_metadata_files(paths)
    assert "package.json" in sel and "README.md" in sel and len(sel)<=rc.MAX_META_FILES

def test_structure_summary():
    s=rc.build_structure_summary("repo","owner","main",["src/app.py","tests/test_a.py","package.json","README.md"])
    assert s["repository"]=="owner/repo" and ".py" in s["languages"] and "tests" in str(s["test_directories"]).lower() or s["test_directories"]

def test_context_block_untrusted_and_budget():
    paths=["package.json","README.md","src/main.py"]
    def fetch(p): return PKG if p=="package.json" else "# Readme" if p=="README.md" else None
    ctx=rc.build_project_context("o","r","main",paths,fetch,{"description":"demo repo","private":False,"language":"Python"})
    assert "untrusted" in ctx["prompt_block"] and "demo repo" in ctx["prompt_block"] and len(ctx["prompt_block"])<=rc.MAX_META_CHARS+200
    assert ctx["projects"]["package.json"]["name"]=="demo"
