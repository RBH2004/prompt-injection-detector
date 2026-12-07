"""FastAPI service for scanning prompts with the trained classifier."""

from pathlib import Path

import joblib
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel


ROOT = Path(__file__).resolve().parent
MODEL_DIR = ROOT / "models"
VECTORIZER_PATH = MODEL_DIR / "vectorizer.joblib"
CLASSIFIER_PATH = MODEL_DIR / "model.joblib"

if not VECTORIZER_PATH.is_file() or not CLASSIFIER_PATH.is_file():
    raise FileNotFoundError(
        "Trained model files are missing. Run `python train.py` before starting the API."
    )

vectorizer = joblib.load(VECTORIZER_PATH)
model = joblib.load(CLASSIFIER_PATH)

app = FastAPI(
    title="Prompt-Injection Firewall API",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


class ScanRequest(BaseModel):
    prompt: str


class ScanResponse(BaseModel):
    risk_score: float
    is_malicious: bool
    triggers: list[str]


@app.post("/api/scan", response_model=ScanResponse)
def scan_prompt(request: ScanRequest) -> ScanResponse:
    """Return the malicious probability and the strongest positive token signals."""
    if not request.prompt.strip():
        raise HTTPException(status_code=422, detail="prompt must not be empty")

    features = vectorizer.transform([request.prompt])
    malicious_class_index = model.classes_.tolist().index(1)
    risk_score = float(model.predict_proba(features)[0][malicious_class_index])

    feature_names = vectorizer.get_feature_names_out()
    coefficients = model.coef_[0]
    row = features.tocsr()
    contributions = [
        (feature_names[feature_index], float(value * coefficients[feature_index]))
        for feature_index, value in zip(row.indices, row.data)
        if value * coefficients[feature_index] > 0
    ]
    contributions.sort(key=lambda item: item[1], reverse=True)
    triggers = [term for term, _ in contributions[:5]]

    return ScanResponse(
        risk_score=risk_score,
        is_malicious=risk_score >= 0.5,
        triggers=triggers,
    )
