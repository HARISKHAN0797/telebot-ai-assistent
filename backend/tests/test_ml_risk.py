"""ML risk prediction tests — feature extraction, labels, predict fallback."""
import numpy as np
import pytest

from app.services import ml_risk


def _fake_intel():
    return {
        "scanned": 3, "python_files": 3, "skipped": 0,
        "files": [{"path": "a.py", "lines": 100, "functions": 5},
                  {"path": "b.py", "lines": 300, "functions": 10},
                  {"path": "c.py", "lines": 50, "functions": 2}],
        "edges": [{"from": "a.py", "to": "b.py"}, {"from": "b.py", "to": "c.py"}],
        "cycles": [["a.py", "b.py", "a.py"]],
        "isolated": ["c.py"],
        "hotspots": [{"file": "b.py", "dependents": 7}],
        "findings": [{"file": "a.py", "kind": "todo", "severity": "low", "detail": "x", "line": 1},
                     {"file": "b.py", "kind": "syntax_error", "severity": "high", "detail": "y", "line": 2}],
        "other_languages": ["js"],
    }


def test_extract_features_shape_and_values():
    row = ml_risk.extract_features(_fake_intel(), ["b.py"], "add auth security")
    assert row.shape == (len(ml_risk.FEATURE_NAMES),)
    assert row[0] == 3 and row[1] == 2 and row[2] == 1   # files, edges, cycles
    assert row[4] == 7                                    # hotspot dependents
    assert row[11] == 1.0 and row[14] == 1.0              # target hotspot + high kw


def test_extract_features_empty_intel_zeros_not_fabricated():
    row = ml_risk.extract_features({}, [], "")
    assert row[0] == 1 and row[1] == 0 and row[2] == 0   # file_count floor=1, rest 0


def test_heuristic_label_buckets():
    low = ml_risk.extract_features({"files": [{"path": "a.py", "lines": 10}],
                                    "edges": [], "cycles": [], "isolated": [],
                                    "hotspots": [], "findings": []}, ["a.py"], "typo fix")
    high = ml_risk.extract_features(_fake_intel(), ["b.py", "a.py", "c.py"],
                                    "delete database migration for production auth")
    assert ml_risk._heuristic_label(low) == "Low"
    assert ml_risk._heuristic_label(high) == "High"


def test_predict_returns_none_without_model(monkeypatch, tmp_path):
    monkeypatch.setattr(ml_risk, "MODEL_PATH", str(tmp_path / "none.joblib"))
    assert ml_risk.predict(_fake_intel(), ["a.py"], "x") is None


def test_predict_with_tiny_model(monkeypatch, tmp_path):
    """Train a 3-sample model in tmp dir and verify predict shape."""
    from sklearn.ensemble import RandomForestClassifier
    import joblib
    X = np.array([[1,0,0,0,0,10,10,0,0,0,0,0,0,5,0],
                  [3,2,0,0,7,100,300,2,1,1,0,1,0,20,1],
                  [5,8,2,1,15,400,900,6,3,2,0.5,1,1,80,1]], dtype=float)
    y = np.array(["Low", "Medium", "High"])
    clf = RandomForestClassifier(n_estimators=10, random_state=0).fit(X, y)
    mp = tmp_path / "m.joblib"
    joblib.dump({"model": clf, "meta": {"trained_at": "t", "cv_accuracy_mean": 0.9}}, mp)
    monkeypatch.setattr(ml_risk, "MODEL_PATH", str(mp))
    out = ml_risk.predict(_fake_intel(), ["b.py"], "add auth security")
    assert out is not None
    assert out["ml_risk_level"] in ("Low", "Medium", "High")
    assert 0 <= out["ml_confidence"] <= 1
    assert "heuristic" in out["label_caveat"]


def test_feature_names_documented():
    assert len(ml_risk.FEATURE_NAMES) == 15
    assert "target_in_hotspot" in ml_risk.FEATURE_NAMES
