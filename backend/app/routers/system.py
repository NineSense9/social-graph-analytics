from __future__ import annotations

from fastapi import APIRouter

from app.schemas import SystemHealthResponse, SystemStatsResponse
from app.storage.manager import get_graph_store, get_store_manager

router = APIRouter(prefix="/api/system", tags=["System"])


@router.get("/health", response_model=SystemHealthResponse)
def get_system_health() -> SystemHealthResponse:
    manager = get_store_manager()
    store = get_graph_store(force_probe=True)
    counts = store.get_counts()
    is_neo4j = store.storage_mode == "neo4j"
    return SystemHealthResponse(
        status="ok",
        neo4j_connected=is_neo4j,
        storage_mode=store.storage_mode,
        neo4j_uri=manager.neo4j_uri,
        node_count=counts["node_count"],
        edge_count=counts["edge_count"],
        anomaly_count=counts["anomaly_count"],
    )


@router.get("/stats", response_model=SystemStatsResponse)
def get_system_stats() -> SystemStatsResponse:
    store = get_graph_store()
    stats = store.get_stats()
    return SystemStatsResponse(**stats)
