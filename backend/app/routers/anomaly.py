from __future__ import annotations

from fastapi import APIRouter, Body, HTTPException

from app.engine.detector import run_anomaly_detection
from app.engine.features import extract_and_persist_features
from app.engine.injector import inject_anomalies_online
from app.schemas import (
    AnomalyDetectRequest,
    AnomalyDetectResponse,
    AnomalyInjectRequest,
    AnomalyInjectResponse,
    ExtractFeaturesResponse,
)
from app.storage.manager import get_graph_store

router = APIRouter(prefix="/api/anomaly", tags=["Graph Anomaly Detection"])


@router.post("/inject", response_model=AnomalyInjectResponse)
def inject_anomalies(
    payload: AnomalyInjectRequest = Body(default_factory=AnomalyInjectRequest),
) -> AnomalyInjectResponse:
    store = get_graph_store()
    try:
        result = inject_anomalies_online(
            store=store,
            ratio=payload.ratio,
            spammer_weight=payload.spammer_weight,
            clique_weight=payload.clique_weight,
            random_bot_weight=payload.random_bot_weight,
            seed=payload.seed,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return AnomalyInjectResponse(**result)


@router.post("/extract-features", response_model=ExtractFeaturesResponse)
def extract_features() -> ExtractFeaturesResponse:
    store = get_graph_store()
    result = extract_and_persist_features(store)
    return ExtractFeaturesResponse(**result)


@router.post("/detect", response_model=AnomalyDetectResponse)
def detect_anomalies(
    payload: AnomalyDetectRequest = Body(default_factory=AnomalyDetectRequest),
) -> AnomalyDetectResponse:
    store = get_graph_store()
    try:
        result = run_anomaly_detection(
            store=store,
            methods=list(payload.methods),
            contamination=payload.contamination,
            primary_method=payload.primary_method,
            top_k=payload.top_k,
            write_back=payload.write_back,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return AnomalyDetectResponse(**result)
