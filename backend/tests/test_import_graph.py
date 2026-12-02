from app.services import import_graph as ig

REPO = {"src/app.py","src/util.py","src/models.py","web/index.js","web/api.js","tests/test_app.py"}

def test_py_direct_import():
    g=ig.build_import_graph({"src/app.py":"import util\nfrom models import X"})
    r=ig.resolve_graph(g,REPO)
    assert "src/util.py" in r["src/app.py"] and "src/models.py" in r["src/app.py"]

def test_py_relative_import():
    g=ig.build_import_graph({"src/pkg/mod.py":"from .util import f\nfrom ..core import g"})
    r=ig.resolve_graph(g,{"src/pkg/mod.py","src/pkg/util.py","src/core.py"})
    assert "src/pkg/util.py" in r["src/pkg/mod.py"]

def test_js_relative_import():
    g=ig.build_import_graph({"web/index.js":"import {x} from './api.js'\nimport y from '../shared/util'"})
    r=ig.resolve_graph(g,{"web/index.js","web/api.js","shared/util.js"})
    assert "web/api.js" in r["web/index.js"] and "shared/util.js" in r["web/index.js"]

def test_external_not_resolved():
    g=ig.build_import_graph({"src/app.py":"import os\nimport requests\nimport numpy"})
    r=ig.resolve_graph(g,REPO)
    assert r["src/app.py"]==[]

def test_circular_safe():
    g=ig.build_import_graph({"a.py":"import b","b.py":"import a"})
    r=ig.resolve_graph(g,{"a.py","b.py"})
    assert r["a.py"]==["b.py"] and r["b.py"]==["a.py"]

def test_expand_selection_limit():
    g=ig.resolve_graph(ig.build_import_graph({"a.py":"import b\nimport c","b.py":"","c.py":"","d.py":""}),{"a.py","b.py","c.py","d.py"})
    sel,ex=ig.expand_selection(["a.py"],g,{"a.py","b.py","c.py","d.py"},limit=2)
    assert len(sel)<=2 and "a.py" in sel

def test_neighbors_both_directions():
    g=ig.resolve_graph(ig.build_import_graph({"main.py":"import helper","helper.py":""}),{"main.py","helper.py"})
    n=ig.neighbors(["helper.py"],g,{"main.py","helper.py"})
    assert "main.py" in n["imported_by"]["helper.py"]

def test_missing_files_safe():
    g=ig.build_import_graph({"x.py":"import nonexistent_mod"})
    r=ig.resolve_graph(g,REPO)
    assert r["x.py"]==[]
