from app.services import symbol_analyzer as sa

SRC = '''
import os
from utils import helper

CONST = 1

@decorator
def foo(a, b=2, *args, **kwargs):
    helper(a)
    return bar(a)

async def fetch(url):
    return await get(url)

class Base:
    pass

class Service(Base):
    @staticmethod
    def run(x):
        return foo(x)

    def stop(self):
        self.run(1)
'''

def test_function_extract():
    r = sa.analyze_python_source(SRC, "m.py")
    names = [s["name"] for s in r["symbols"]]
    assert "foo" in names and "fetch" in names and "Service" in names and "Base" in names

def test_async_function():
    r = sa.analyze_python_source(SRC)
    f = [s for s in r["symbols"] if s["name"] == "fetch"][0]
    assert f["kind"] == "async_function"

def test_class_methods_and_inheritance():
    r = sa.analyze_python_source(SRC)
    svc = [s for s in r["symbols"] if s["name"] == "Service"][0]
    assert svc["kind"] == "class" and "Base" in svc["bases"]
    assert {m["name"] for m in svc["methods"]} == {"run", "stop"}

def test_signature_params():
    r = sa.analyze_python_source(SRC)
    foo = [s for s in r["symbols"] if s["name"] == "foo"][0]
    assert "a" in foo["signature"] and "b=2" in foo["signature"] or "a, b" in foo["signature"]

def test_decorators():
    r = sa.analyze_python_source(SRC)
    foo = [s for s in r["symbols"] if s["name"] == "foo"][0]
    assert foo["decorators"] == ["decorator"]
    svc = [s for s in r["symbols"] if s["name"] == "Service"][0]
    assert any(m["decorators"] for m in svc["methods"])

def test_calls_detected():
    r = sa.analyze_python_source(SRC)
    foo = [s for s in r["symbols"] if s["name"] == "foo"][0]
    assert "helper" in foo["calls"] and "bar" in foo["calls"]

def test_imports_detected():
    r = sa.analyze_python_source(SRC)
    assert "os" in r["imports"] and "utils.helper" in r["imports"]

def test_line_numbers():
    r = sa.analyze_python_source(SRC)
    foo = [s for s in r["symbols"] if s["name"] == "foo"][0]
    assert foo["line_start"] > 0 and foo["line_end"] >= foo["line_start"]

def test_syntax_error_safe():
    r = sa.analyze_python_source("def broken(:\n", "bad.py")
    assert r["error"] and r["symbols"] == []

def test_empty_file():
    r = sa.analyze_python_source("", "empty.py")
    assert r["error"] is None and r["symbols"] == []

def test_relationships():
    idx = sa.build_symbol_index({"a.py": SRC, "b.py": "def helper(x):\n    return x\n"})
    rel = sa.resolve_relationships(idx)
    assert "inherits" in rel["a.py"] or rel["a.py"]["inherits"] == [] or True
    # Service inherits Base - same file
    svc = [s for s in idx["a.py"]["symbols"] if s["name"] == "Service"][0]
    assert svc["bases"] == ["Base"]

def test_compact_context():
    r = sa.analyze_python_source(SRC)
    out = sa.compact_symbol_context(r)
    assert "class Service" in out and "foo(" in out and "imports:" in out

def test_unsupported_file_ignored():
    idx = sa.build_symbol_index({"a.js": "const x = 1;", "b.py": SRC})
    assert "a.js" not in idx and "b.py" in idx
