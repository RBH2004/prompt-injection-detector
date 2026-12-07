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

    data = pd.read_csv(DATA_PATH, dtype=str, keep_default_na=False, low_memory=False)
    columns_by_name = {
        str(column).strip().casefold(): column for column in data.columns
    }
    required_columns = {"prompt", "ismalicious"}
    missing_columns = required_columns.difference(columns_by_name)
    if missing_columns:
        raise ValueError(
            f"MPDD.csv is missing required columns: {', '.join(sorted(missing_columns))}"
        )

    # Rejoin comma-split prompt fragments; the final non-empty cell is the label.
    records = []
    dropped_rows = 0
    for row in data.itertuples(index=False, name=None):
        values = tuple(str(value).strip() for value in row)
        label_index = next(
            (index for index in range(len(values) - 1, -1, -1) if values[index]),
            None,
        )
        if label_index is None:
            dropped_rows += 1
            continue

        label = pd.to_numeric(values[label_index], errors="coerce")
        prompt = ",".join(values[:label_index]).strip()
        if pd.isna(label) or not prompt:
            dropped_rows += 1
            continue
        if label not in (0, 1):
            raise ValueError("isMalicious labels must be encoded as 0 or 1.")
        records.append((prompt, int(label)))

    data = pd.DataFrame(records, columns=["prompt", "isMalicious"])
    if dropped_rows:
        print(
            f"Dropped {dropped_rows} row(s) with missing prompts/labels "
            "or unparseable labels."
        )
    if data.empty:
        raise ValueError("MPDD.csv has no usable rows after removing missing values.")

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
