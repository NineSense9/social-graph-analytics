from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Query

from app.schemas import (
    CommonFriendsQueryResponse,
    FriendsQueryResponse,
    NHopQueryResponse,
    ShortestPathQueryResponse,
)
from app.storage.manager import get_graph_store

router = APIRouter(prefix="/api/query", tags=["Graph Query"])


@router.get("/friends", response_model=FriendsQueryResponse)
def query_friends(
    user_id: str = Query(..., min_length=1),
    direction: Literal["all", "outgoing", "incoming", "mutual"] = Query(default="all"),
) -> FriendsQueryResponse:
    store = get_graph_store()
    result = store.query_friends(user_id=user_id.strip(), direction=direction)
    if result is None:
        raise HTTPException(status_code=404, detail=f"用户 '{user_id}' 不存在")
    return FriendsQueryResponse(**result)


@router.get("/common-friends", response_model=CommonFriendsQueryResponse)
def query_common_friends(
    user_a: str = Query(..., min_length=1),
    user_b: str = Query(..., min_length=1),
) -> CommonFriendsQueryResponse:
    store = get_graph_store()
    try:
        result = store.query_common_friends(user_a=user_a.strip(), user_b=user_b.strip())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        msg = exc.args[0] if exc.args else "查询用户不存在"
        raise HTTPException(status_code=404, detail=msg) from exc
    return CommonFriendsQueryResponse(**result)


@router.get("/shortest-path", response_model=ShortestPathQueryResponse)
def query_shortest_path(
    user_a: str = Query(..., min_length=1),
    user_b: str = Query(..., min_length=1),
    max_hops: int = Query(default=8, ge=1, le=15),
    directed: bool = Query(default=False),
) -> ShortestPathQueryResponse:
    store = get_graph_store()
    try:
        result = store.query_shortest_path(
            user_a=user_a.strip(),
            user_b=user_b.strip(),
            max_hops=max_hops,
            directed=directed,
        )
    except KeyError as exc:
        msg = exc.args[0] if exc.args else "查询用户不存在"
        raise HTTPException(status_code=404, detail=msg) from exc
    return ShortestPathQueryResponse(**result)


@router.get("/n-hop", response_model=NHopQueryResponse)
def query_n_hop(
    user_id: str = Query(..., min_length=1),
    hops: int = Query(default=2, ge=1, le=4),
    limit: int = Query(default=250, ge=1, le=2000),
) -> NHopQueryResponse:
    store = get_graph_store()
    result = store.query_n_hop(user_id=user_id.strip(), hops=hops, limit=limit)
    if result is None:
        raise HTTPException(status_code=404, detail=f"用户 '{user_id}' 不存在")
    return NHopQueryResponse(**result)
