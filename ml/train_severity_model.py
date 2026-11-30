"""
Train and evaluate Disaster Mind's explainable ML severity estimation model.

IMPORTANT TRANSPARENCY NOTICE:
Because verified real-world labeled multi-hazard incident severity datasets are not
bundled locally, this script generates a clearly labeled SYNTHETIC training & held-out
evaluation dataset (ml/data/synthetic_disaster_severity.csv). All precision, recall,
F1-score, and confusion matrix metrics reflect held-out performance on SYNTHETIC data
and are documented explicitly as such.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "ml" / "data"
ARTIFACT_DIR = ROOT_DIR / "ml" / "artifacts"
CLASSES = ["low", "moderate", "high", "critical"]

CATEGORIES = [
    "flood",
    "earthquake",
    "cyclone",
    "landslide",
    "fire",
    "drought",
    "industrial_accident",
    "other",
]
ROAD_CONDITIONS = ["open", "partially_blocked", "blocked", "unknown"]


def generate_synthetic_dataset(n_samples: int = 1600, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)

    category = rng.choice(CATEGORIES, size=n_samples, p=[0.24, 0.14, 0.14, 0.12, 0.14, 0.08, 0.08, 0.06])
    affected_population = np.round(np.exp(rng.uniform(1.0, 6.4, size=n_samples))).astype(int)
    injuries_count = np.where(
        rng.random(n_samples) < 0.65,
        rng.poisson(lam=np.clip(affected_population * 0.06, 0.2, 40)),
        0,
    )
    missing_count = np.where(
        rng.random(n_samples) < 0.30,
        rng.poisson(lam=np.clip(affected_population * 0.025, 0.1, 15)),
        0,
    )
    needs_medical = (injuries_count > 0) | (rng.random(n_samples) < 0.35)
    needs_food_water = (affected_population > 20) | (rng.random(n_samples) < 0.45)
    needs_shelter = (affected_population > 15) | (rng.random(n_samples) < 0.40)
    road_condition = rng.choice(ROAD_CONDITIONS, size=n_samples, p=[0.30, 0.28, 0.27, 0.15])
    vulnerable_count = rng.integers(0, 4, size=n_samples)
    hazard_indicator_count = rng.integers(0, 5, size=n_samples)

    # Underlying stochastic severity score + realistic label noise
    cat_weight = np.array([
        {"flood": 1.15, "earthquake": 1.30, "cyclone": 1.25, "landslide": 1.15,
         "fire": 1.10, "drought": 0.75, "industrial_accident": 1.25, "other": 0.85}[c]
        for c in category
    ])
    road_penalty = np.array([
        {"open": 0.0, "unknown": 0.4, "partially_blocked": 0.8, "blocked": 1.6}[r]
        for r in road_condition
    ])

    raw_score = (
        np.log1p(affected_population) * 0.85
        + np.log1p(injuries_count) * 1.15
        + np.log1p(missing_count) * 1.35
        + needs_medical.astype(float) * 1.1
        + needs_shelter.astype(float) * 0.55
        + road_penalty
        + vulnerable_count * 0.55
        + hazard_indicator_count * 0.5
        + cat_weight
        + rng.normal(0.0, 0.75, size=n_samples)
    )

    q25, q55, q80 = np.quantile(raw_score, [0.25, 0.55, 0.80])
    labels = np.where(
        raw_score >= q80,
        "critical",
        np.where(raw_score >= q55, "high", np.where(raw_score >= q25, "moderate", "low")),
    )

    df = pd.DataFrame(
        {
            "is_synthetic_record": True,
            "category": category,
            "affected_population": affected_population,
            "injuries_count": injuries_count,
            "missing_count": missing_count,
            "needs_medical": needs_medical.astype(int),
            "needs_food_water": needs_food_water.astype(int),
            "needs_shelter": needs_shelter.astype(int),
            "road_condition": road_condition,
            "vulnerable_count": vulnerable_count,
            "hazard_indicator_count": hazard_indicator_count,
            "severity_label": labels,
        }
    )
    return df


def train_and_evaluate() -> dict:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)

    df = generate_synthetic_dataset(n_samples=1600, seed=42)
    csv_path = DATA_DIR / "synthetic_disaster_severity.csv"
    df.to_csv(csv_path, index=False)

    feature_cols = [
        "category",
        "affected_population",
        "injuries_count",
        "missing_count",
        "needs_medical",
        "needs_food_water",
        "needs_shelter",
        "road_condition",
        "vulnerable_count",
        "hazard_indicator_count",
    ]
    X = df[feature_cols]
    y = df["severity_label"]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, random_state=42, stratify=y
    )

    cat_features = ["category", "road_condition"]
    num_features = [c for c in feature_cols if c not in cat_features]

    preprocessor = ColumnTransformer(
        transformers=[
            ("cat", OneHotEncoder(handle_unknown="ignore"), cat_features),
            ("num", StandardScaler(), num_features),
        ]
    )

    candidates = {
        "RandomForestClassifier": RandomForestClassifier(
            n_estimators=180, max_depth=10, min_samples_leaf=3, random_state=42
        ),
        "LogisticRegression": LogisticRegression(max_iter=1000, random_state=42),
    }

    best_name = ""
    best_pipe = None
    best_f1 = -1.0
    benchmarks = {}

    for name, clf in candidates.items():
        pipe = Pipeline([("prep", preprocessor), ("clf", clf)])
        pipe.fit(X_train, y_train)
        preds = pipe.predict(X_test)
        macro_f1 = float(f1_score(y_test, preds, average="macro"))
        acc = float(accuracy_score(y_test, preds))
        benchmarks[name] = {"macro_f1": round(macro_f1, 4), "accuracy": round(acc, 4)}
        if macro_f1 > best_f1:
            best_f1 = macro_f1
            best_name = name
            best_pipe = pipe

    assert best_pipe is not None
    y_pred = best_pipe.predict(X_test)
    cm = confusion_matrix(y_test, y_pred, labels=CLASSES).tolist()
    report = classification_report(y_test, y_pred, labels=CLASSES, output_dict=True)

    metrics = {
        "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
        "macro_precision": round(float(precision_score(y_test, y_pred, average="macro")), 4),
        "macro_recall": round(float(recall_score(y_test, y_pred, average="macro")), 4),
        "macro_f1": round(float(f1_score(y_test, y_pred, average="macro")), 4),
        "weighted_f1": round(float(f1_score(y_test, y_pred, average="weighted")), 4),
        "per_class": {
            cls: {
                "precision": round(float(report[cls]["precision"]), 4),
                "recall": round(float(report[cls]["recall"]), 4),
                "f1_score": round(float(report[cls]["f1-score"]), 4),
                "support": int(report[cls]["support"]),
            }
            for cls in CLASSES
        },
        "benchmarks": benchmarks,
        "train_samples": len(X_train),
        "test_samples": len(X_test),
    }

    model_path = ARTIFACT_DIR / "severity_model_v1.joblib"
    joblib.dump(best_pipe, model_path)

    eval_summary = {
        "model_name": "disaster_severity_classifier",
        "version": "1.0.0-synthetic",
        "algorithm": best_name,
        "is_synthetic": True,
        "training_samples": len(df),
        "class_labels": CLASSES,
        "metrics": metrics,
        "confusion_matrix": cm,
        "limitations": (
            "Trained on a synthetic multi-hazard dataset (1,600 generated records) because verified "
            "labeled local disaster severity outcomes were unavailable. Metrics represent held-out "
            "synthetic test performance only and must NOT be interpreted as real-world clinical or "
            "operational accuracy. Predictions support human verification, never replace it."
        ),
        "artifact_path": str(model_path.relative_to(ROOT_DIR)).replace("\\", "/"),
        "trained_at": datetime.now(timezone.utc).isoformat(),
    }

    eval_path = ARTIFACT_DIR / "severity_eval_v1.json"
    eval_path.write_text(json.dumps(eval_summary, indent=2), encoding="utf-8")
    return eval_summary


if __name__ == "__main__":
    summary = train_and_evaluate()
    print(json.dumps(summary, indent=2))
