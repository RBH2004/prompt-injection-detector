"""Train the prompt-injection classifier from MPDD.csv."""

from pathlib import Path

import joblib
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, f1_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline


ROOT = Path(__file__).resolve().parent
DATA_PATH = ROOT / "MPDD.csv"
MODEL_DIR = ROOT / "models"


def main() -> None:
    """Load, evaluate, and save the TF-IDF/logistic-regression model."""
    if not DATA_PATH.is_file():
        raise FileNotFoundError(
            f"Dataset not found at {DATA_PATH}. Place MPDD.csv next to train.py."
        )

    data = pd.read_csv(DATA_PATH)
    required_columns = {"prompt", "isMalicious"}
    missing_columns = required_columns.difference(data.columns)
    if missing_columns:
        raise ValueError(
            f"MPDD.csv is missing required columns: {', '.join(sorted(missing_columns))}"
        )

    original_rows = len(data)
    data = data.dropna(subset=["prompt", "isMalicious"]).copy()
    nonblank_prompts = data["prompt"].astype(str).str.strip().ne("")
    data = data.loc[nonblank_prompts].copy()
    dropped_rows = original_rows - len(data)
    if dropped_rows:
        print(f"Dropped {dropped_rows} row(s) with missing prompts or labels.")
    if data.empty:
        raise ValueError("MPDD.csv has no usable rows after removing missing values.")

    data["isMalicious"] = pd.to_numeric(data["isMalicious"], errors="raise")
    labels = set(data["isMalicious"].unique())
    if not labels.issubset({0, 1}) or labels != {0, 1}:
        raise ValueError(
            "isMalicious must contain both classes, encoded as 0 (safe) and 1 (malicious)."
        )

    prompts = data["prompt"].astype(str)
    targets = data["isMalicious"].astype(int)
    class_counts = targets.value_counts()
    if len(data) < 6 or class_counts.min() < 2:
        raise ValueError(
            "At least 6 usable rows and at least 2 examples of each class are needed "
            "for an 80/20 stratified split."
        )

    x_train, x_test, y_train, y_test = train_test_split(
        prompts,
        targets,
        test_size=0.2,
        random_state=42,
        stratify=targets,
    )

    pipeline = Pipeline(
        [
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2))),
            ("classifier", LogisticRegression(max_iter=1000, solver="liblinear")),
        ]
    )
    pipeline.fit(x_train, y_train)

    predictions = pipeline.predict(x_test)
    print(f"Test accuracy: {accuracy_score(y_test, predictions):.4f}")
    print(f"Test F1-score: {f1_score(y_test, predictions, pos_label=1, zero_division=0):.4f}")
    print(
        classification_report(
            y_test,
            predictions,
            labels=[0, 1],
            target_names=["Safe", "Malicious"],
            zero_division=0,
        )
    )

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipeline.named_steps["tfidf"], MODEL_DIR / "vectorizer.joblib")
    joblib.dump(pipeline.named_steps["classifier"], MODEL_DIR / "model.joblib")
    print(f"Saved vectorizer and classifier to {MODEL_DIR}")


if __name__ == "__main__":
    main()
