from app.services import blast_radius as br

def test_importer_count():
    fc={"a.py":"import b","b.py":"","c.py":"import b"}
    r=br.analyze_blast_radius(["b.py"],fc)
    pf=[f for f in r["per_file"] if f["file"]=="b.py"][0]
    assert pf["downstream_importers"]==2

def test_protected_path_detected():
    r=br.analyze_blast_radius(["src/reconciler/x.py"],{"src/reconciler/x.py":""})
    assert r["protected_paths_detected"] and r["requires_authorization"]

def test_signature_change():
    before={"m.py":"def foo(a, b):\n    pass\nclass Bar:\n    pass\n"}
    after={"m.py":"def foo(a):\n    pass\n"}
    r=br.detect_signature_changes(before,after)
    assert r["has_breaking_changes"] and any('foo' in s for c in r['signature_changes'] for s in c['removed_signatures'])

def test_no_change():
    c="def foo(a):\n    pass\n"
    assert not br.detect_signature_changes({"m.py":c},{"m.py":c})["has_breaking_changes"]
