from app.services import repo_intel

PY_A = "import os\nfrom app.services.b import helper\n\ndef f():\n    return helper()\n"
PY_B = "from app.services.c import x\n# TODO: fix this\n"
PY_C = "def g():\n    pass\n"


def _intel():
    files = {
        "app/a.py": repo_intel.scan_python_file("app/a.py", PY_A),
        "app/services/b.py": repo_intel.scan_python_file("app/services/b.py", PY_B),
        "app/services/c.py": repo_intel.scan_python_file("app/services/c.py", PY_C),
    }
    mod_to_file = {repo_intel._module_name(p): p for p in files}
    edges = []
    for p, r in files.items():
        for d in r["deps"]:
            for known, fp in mod_to_file.items():
                if known == d or known.startswith(d + ".") or d.startswith(known + "."):
                    edges.append({"from": p, "to": fp})
                    break
    findings = [{"file": p, **f} for p, r in files.items() for f in r["findings"]]
    return {"edges": edges, "findings": findings}


def test_parse_python_imports_finds_local_deps():
    deps = repo_intel.parse_python_imports(PY_A, "app.a")
    assert any("services.b" in d or "app.services.b" in d for d in deps)


def test_scan_detects_todo_and_function():
    r = repo_intel.scan_python_file("app/services/b.py", PY_B)
    assert any(f["kind"] == "todo" for f in r["findings"])
    assert len(r["functions"]) == 0


def test_scan_syntax_error_is_finding_not_crash():
    r = repo_intel.scan_python_file("bad.py", "def broken(:\n")
    assert any(f["kind"] == "syntax_error" for f in r["findings"])


def test_impact_analysis_reverse_deps():
    intel = _intel()
    res = repo_intel.impact_analysis(intel, ["app/services/b.py"])
    assert "app/a.py" in res["indirect_affected"]
    assert res["impact_level"] in ("low", "medium", "high")


def test_mermaid_uses_real_edges_only():
    m = repo_intel.mermaid_architecture(_intel())
    assert "graph TD" in m and "-->" in m


def test_static_review_labels_source():
    r = repo_intel.static_review(_intel())
    assert r["review_type"] == "static_analysis" and 0 <= r["score"] <= 100
    assert all(f["source"] == "static_analysis" for f in r["findings"])


def test_dependency_path_finds_chain():
    intel = {"edges": [{"from": "a.py", "to": "b.py"},
                       {"from": "b.py", "to": "c.py"},
                       {"from": "x.py", "to": "y.py"}]}
    p = repo_intel.dependency_path(intel, "a.py", "c.py")
    assert p == ["a.py", "b.py", "c.py"]
    assert repo_intel.dependency_path(intel, "a.py", "y.py") is None
    assert repo_intel.dependency_path(intel, "a.py", "a.py") == ["a.py"]


def test_graph_payload_nodes_edges_highlight():
    intel = {"files": [{"path": "a.py", "lines": 10, "functions": [{"name": "f", "line": 1}],
                        "classes": [], "function_count": 1}],
             "edges": [{"from": "a.py", "to": "b.py"}],
             "cycles": [], "isolated": ["b.py"], "hotspots": []}
    g = repo_intel.graph_payload(intel, ["a.py"])
    assert len(g["nodes"]) == 1 and g["nodes"][0]["highlighted"] is True
    assert g["edges"] == [{"from": "a.py", "to": "b.py"}]
    assert g["isolated"] == ["b.py"]
