from app.services import change_impact as ci

FILES = {
    "src/core.py": "def helper(x):\n    return x+1\n\nclass Engine:\n    def run(self):\n        return helper(1)\n",
    "src/user.py": "from core import helper\n\ndef get_user():\n    return helper(2)\n",
    "src/admin.py": "from user import get_user\n\ndef admin():\n    return get_user()\n",
    "tests/test_core.py": "from core import helper\n\ndef test_helper():\n    assert helper(1)==2\n",
    "src/broken.py": "def bad(:\n",
}
PATHS = list(FILES.keys())

def test_direct_caller_detection():
    r = ci.analyze_impact(["src/core.py"], FILES, all_repo_paths=PATHS)
    assert "src/user.py" in r["directly_affected_files"]
    assert r["impact_level"] in ("LOW","MEDIUM","HIGH")

def test_indirect_impact():
    r = ci.analyze_impact(["src/core.py"], FILES, all_repo_paths=PATHS)
    assert "src/admin.py" in (r["indirectly_affected_files"] + r["directly_affected_files"])

def test_inheritance_impact():
    fc = {"a.py": "class Base:\n    pass\n", "b.py": "from a import Base\nclass Child(Base):\n    pass\n"}
    r = ci.analyze_impact(["a.py"], fc, all_repo_paths=list(fc))
    assert "b.py" in r["directly_affected_files"]

def test_modified_file_identification():
    r = ci.analyze_impact(["src/core.py"], FILES, all_repo_paths=PATHS)
    assert r["modified_files"] == ["src/core.py"]
    assert "helper" in r["modified_symbols"].get("src/core.py", []) or "Engine" in str(r["modified_symbols"])

def test_test_discovery():
    r = ci.analyze_impact(["src/core.py"], FILES, all_repo_paths=PATHS)
    assert "tests/test_core.py" in r["candidate_test_files"]

def test_unresolved_dependencies():
    fc = {"a.py": "import nonexistent\ndef f():\n    return undefined_call()\n"}
    r = ci.analyze_impact(["a.py"], fc, all_repo_paths=list(fc))
    assert isinstance(r["unresolved_relationships"], list)

def test_circular_safe():
    fc = {"a.py": "import b\ndef fa():\n    return fb()\n", "b.py": "import a\ndef fb():\n    return fa()\n"}
    r = ci.analyze_impact(["a.py"], fc, all_repo_paths=list(fc))
    assert r["impact_level"] in ("LOW","MEDIUM","HIGH")

def test_syntax_error_safe():
    r = ci.analyze_impact(["src/broken.py"], FILES, all_repo_paths=PATHS)
    assert r["impact_level"] in ("LOW","MEDIUM","HIGH")

def test_missing_file():
    r = ci.analyze_impact(["nonexistent.py"], FILES, all_repo_paths=PATHS)
    assert r["modified_files"] == ["nonexistent.py"]

def test_impact_levels():
    # LOW: isolated file
    fc = {"only.py": "def f():\n    return 1\n"}
    r = ci.analyze_impact(["only.py"], fc, all_repo_paths=list(fc))
    assert r["impact_level"] == "LOW"
    # HIGH: protected path touched
    fc2 = {"reconciler/core.py": "def f():\n    pass\n"}
    r2 = ci.analyze_impact(["reconciler/core.py"], fc2, all_repo_paths=list(fc2))
    assert r2["impact_level"] == "HIGH"

def test_limits():
    many = {f"f{i}.py": "def f():\n    pass\n" for i in range(60)}
    r = ci.analyze_impact(["f0.py"], many, all_repo_paths=list(many))
    assert r["counts"]["direct"] <= 40

def test_result_structure():
    r = ci.analyze_impact(["src/core.py"], FILES, all_repo_paths=PATHS)
    for k in ["modified_files","directly_affected_files","indirectly_affected_files",
              "candidate_test_files","unresolved_relationships","impact_level","limitations"]:
        assert k in r
