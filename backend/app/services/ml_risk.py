"""
ML-assisted risk prediction for TELEBOT.

HONEST SCOPE: features are extracted from REAL repository intelligence runs
(Python AST dependency graph, debt findings, coupling metrics). Training labels
are derived from a documented heuristic formula applied to those same features
— the model learns to approximate the heuristic at scale, NOT a ground-truth
security label. Always report ml_* fields alongside the heuristic score and
never present this as a certified risk measurement.
"""

import json
import logging
import os
import time
from typing import Dict, List, Optional

import joblib
import numpy as np

from app.services import repo_intel

logger = logging.getLogger(__name__)

MODEL_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "models")
MODEL_PATH = os.path.join(MODEL_DIR, "risk_model.joblib")
META_PATH = os.path.join(MODEL_DIR, "risk_model_meta.json")

# Public repos used to build the training set (real intel runs, bounded fetch)
TRAINING_REPOS = [
    "https://github.com/pallets/click",
    "https://github.com/pallets/markupsafe",
    "https://github.com/pallets/itsdangerous",
    "https://github.com/bottlepy/bottle",
    "https://github.com/encode/httpx",
    "https://github.com/psf/requests",
    "https://github.com/pypa/packaging",
    "https://github.com/pallets/jinja",
]

FEATURE_NAMES = [
    "file_count", "edge_count", "cycle_count", "isolated_count",
    "hotspot_max_dependents", "avg_file_lines", "max_file_lines",
    "finding_count", "high_findings", "other_lang_count",
    "skipped_ratio", "target_in_hotspot", "target_isolated",
    "change_len", "high_risk_keyword",
]

RISK_LEVELS = ["Low", "Medium", "High"]


def _heuristic_label(features: np.ndarray) -> str:
    """Documented label function: maps feature vector -> risk bucket.
    This is the 'teacher' — transparent and inspectable, not ground truth."""
    (file_count, edge_count, cycle_count, isolated_count, hotspot_max,
     avg_lines, max_lines, findings, high_findings, other_langs,
     skipped_ratio, t_hotspot, t_isolated, change_len, high_kw) = features
    score = 0.0
    score += min(30.0, edge_count / max(1.0, file_count) * 20.0)      # coupling
    score += min(25.0, cycle_count * 6.0)                              # cycles
    score += min(20.0, findings * 2.0 + high_findings * 6.0)           # debt density
    score += min(15.0, max_lines / 150.0)                              # file size
    score += 12.0 if t_hotspot else 0.0                                # touching hub
    score += 8.0 if t_isolated else 0.0                                # isolated change
    score += 12.0 if high_kw else 0.0                                  # risky keywords
    score += min(10.0, change_len / 150.0)                             # request size
    if score < 30:
        return "Low"
    if score < 60:
        return "Medium"
    return "High"


def extract_features(intel: dict, target_files: List[str],
                     change_request: str) -> np.ndarray:
    """Feature vector from REAL repo_intel output. Never invents data —
    missing intel yields zeros, not fabricated values."""
    files = intel.get("files") or []
    file_count = max(1, len(files))
    edge_count = len(intel.get("edges") or [])
    cycle_count = len(intel.get("cycles") or [])
    isolated = set(intel.get("isolated") or [])
    connected = {e["from"] for e in intel.get("edges", [])} | \
                {e["to"] for e in intel.get("edges", [])}
    isolated_count = len(isolated)
    hotspots = {h["file"]: h["dependents"] for h in intel.get("hotspots") or []}
    hotspot_max = max(hotspots.values()) if hotspots else 0
    lines = [f.get("lines", 0) for f in files] or [0]
    avg_lines = float(np.mean(lines))
    max_lines = float(max(lines))
    findings = intel.get("findings") or []
    finding_count = len(findings)
    high_findings = sum(1 for f in findings if f.get("severity") == "high")
    other_langs = len(intel.get("other_languages") or [])
    skipped_ratio = (intel.get("skipped") or 0) / max(1, intel.get("python_files") or 1)
    targets = set(target_files or [])
    t_hotspot = 1.0 if any(t in hotspots for t in targets) else 0.0
    t_isolated = 1.0 if any(t in isolated for t in targets) else 0.0
    change_len = float(len(change_request or ""))
    high_kw = 1.0 if any(k in (change_request or "").lower() for k in
                         ("auth", "security", "delete", "migration", "production")) else 0.0
    return np.array([file_count, edge_count, cycle_count, isolated_count,
                     hotspot_max, avg_lines, max_lines, finding_count,
                     high_findings, other_langs, skipped_ratio,
                     t_hotspot, t_isolated, change_len, high_kw],
                    dtype=float)


def _repo_feature_rows(repo_url: str, cache: dict) -> List[np.ndarray]:
    """Build several feature rows per repo by varying the simulated change."""
    if repo_url not in cache:
        try:
            cache[repo_url] = repo_intel.analyze_repository_intel(repo_url)
        except Exception as e:
            logger.warning(f"training repo fetch failed {repo_url}: {e}")
            cache[repo_url] = None
    intel = cache[repo_url]
    if not intel or not intel.get("scanned"):
        return []
    files = [f["path"] for f in intel.get("files", [])]
    scenarios = [
        (files[:1] or [], "update readme comment"),
        (files[:2] or files[:1], "refactor helper functions"),
        (files[:3] or files[:1], "add security validation to authentication flow"),
        (files, "delete unused code and update database migration"),
    ]
    return [extract_features(intel, t, c) for t, c in scenarios]


def train_model(repos: Optional[List[str]] = None, save: bool = True) -> dict:
    """Train RandomForest on features from REAL repo_intel runs.
    Labels come from _heuristic_label (documented proxy, not ground truth)."""
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.model_selection import cross_val_score
    from sklearn.metrics import classification_report

    repos = repos or TRAINING_REPOS
    cache = {}
    X, y = [], []
    for repo in repos:
        for row in _repo_feature_rows(repo, cache):
            X.append(row)
            y.append(_heuristic_label(row))
    if len(set(y)) < 2 or len(X) < 8:
        raise ValueError(f"Insufficient training diversity: {len(X)} rows, classes={set(y)}")
    X = np.array(X)
    y = np.array(y)
    clf = RandomForestClassifier(n_estimators=100, random_state=42, n_jobs=-1)
    scores = cross_val_score(clf, X, y, cv=min(5, len(X) // 2), scoring="accuracy")
    clf.fit(X, y)
    meta = {
        "trained_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "repos_used": [r for r in repos if cache.get(r)],
        "n_samples": len(X),
        "class_distribution": {k: int(v) for k, v in zip(*np.unique(y, return_counts=True))},
        "cv_accuracy_mean": float(scores.mean()),
        "cv_accuracy_std": float(scores.std()),
        "cv_scores": [float(s) for s in scores],
        "label_source": "heuristic_formula_proxy_not_ground_truth",
        "feature_names": FEATURE_NAMES,
        "sklearn_version": __import__("sklearn").__version__,
    }
    report = classification_report(y, clf.predict(X), output_dict=True, zero_division=0)
    meta["train_report"] = {k: {kk: float(vv) for kk, vv in v.items()} for k, v in report.items() if isinstance(v, dict)}
    if save:
        os.makedirs(MODEL_DIR, exist_ok=True)
        joblib.dump({"model": clf, "meta": meta}, MODEL_PATH)
        with open(META_PATH, "w") as f:
            json.dump(meta, f, indent=2)
    logger.info(f"risk model trained: {len(X)} samples, cv_acc={scores.mean():.3f}")
    return meta


def load_model() -> Optional[dict]:
    if not os.path.exists(MODEL_PATH):
        return None
    try:
        return joblib.load(MODEL_PATH)
    except Exception as e:
        logger.warning(f"risk model load failed: {e}")
        return None


def predict(intel: dict, target_files: List[str],
            change_request: str) -> Optional[Dict]:
    """Return ML prediction or None if model/features unavailable."""
    bundle = load_model()
    if not bundle:
        return None
    try:
        X = extract_features(intel, target_files, change_request).reshape(1, -1)
        clf = bundle["model"]
        proba = clf.predict_proba(X)[0]
        classes = list(clf.classes_)
        idx = int(np.argmax(proba))
        return {
            "ml_risk_level": classes[idx],
            "ml_confidence": round(float(proba[idx]), 3),
            "ml_probabilities": {c: round(float(p), 3) for c, p in zip(classes, proba)},
            "model_trained_at": bundle["meta"].get("trained_at"),
            "cv_accuracy": bundle["meta"].get("cv_accuracy_mean"),
            "label_caveat": "ML approximates a documented heuristic formula on real repo features; not a certified risk measure.",
        }
    except Exception as e:
        logger.warning(f"ml risk prediction failed: {e}")
        return None


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    meta = train_model()
    print(json.dumps({k: v for k, v in meta.items() if k != "train_report"}, indent=2))
