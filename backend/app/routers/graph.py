from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException, Query

from app.schemas import (
    EdgeCreateRequest,
    EdgeListItem,
    GraphData,
    GraphNode,
    PaginatedEdgesResponse,
    PaginatedUsersResponse,
    SimpleMessageResponse,
    UserCreateRequest,
    UserDeleteResponse,
    UserDetailResponse,
    UserUpdateRequest,
)
from app.storage.manager import get_graph_store

router = APIRouter(prefix="/api/graph", tags=["Graph CRUD"])


@router.get("/subgraph", response_model=GraphData)
def get_subgraph(
    limit: int = Query(default=250, ge=1, le=2000),
    department: str = Query(default=""),
    prioritize_anomalies: bool = Query(default=True),
) -> GraphData:
    store = get_graph_store()
    data = store.get_subgraph(
        limit=limit,
        department=department,
        prioritize_anomalies=prioritize_anomalies,
    )
    return GraphData(**data)


@router.get("/users", response_model=PaginatedUsersResponse)
def list_users(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=5000),
    keyword: str = Query(default=""),
    department: str = Query(default=""),
    anomaly_filter: Literal["all", "gt_anomaly", "pred_anomaly", "normal"] = Query(default="all"),
) -> PaginatedUsersResponse:
    store = get_graph_store()
    items, total = store.list_users(
        page=page,
        page_size=page_size,
        keyword=keyword,
        department=department,
        anomaly_filter=anomaly_filter,
    )
    return PaginatedUsersResponse(
        items=[GraphNode(**u) for u in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/users/{user_id}", response_model=UserDetailResponse)
def get_user_detail(user_id: str) -> UserDetailResponse:
    store = get_graph_store()
    detail = store.get_user_detail(user_id)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"用户 '{user_id}' 不存在")
    return UserDetailResponse(**detail)


@router.post("/users", response_model=GraphNode)
def create_user(payload: UserCreateRequest) -> GraphNode:
    store = get_graph_store()
    try:
        created = store.create_user(payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return GraphNode(**created)


@router.put("/users/{user_id}", response_model=GraphNode)
def update_user(user_id: str, payload: UserUpdateRequest) -> GraphNode:
    store = get_graph_store()
    updates = payload.model_dump(exclude_unset=True)
    updated = store.update_user(user_id, updates)
    if updated is None:
        raise HTTPException(status_code=404, detail=f"用户 '{user_id}' 不存在")
    return GraphNode(**updated)


@router.delete("/users/{user_id}", response_model=UserDeleteResponse)
def delete_user(user_id: str) -> UserDeleteResponse:
    store = get_graph_store()
    ok = store.delete_user(user_id)
    if not ok:
        raise HTTPException(status_code=404, detail=f"用户 '{user_id}' 不存在")
    return UserDeleteResponse(message="用户已删除", deleted_id=user_id)


@router.get("/edges", response_model=PaginatedEdgesResponse)
def list_edges(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=5000),
    source: str = Query(default=""),
    target: str = Query(default=""),
    keyword: str = Query(default=""),
) -> PaginatedEdgesResponse:
    store = get_graph_store()
    items, total = store.list_edges(
        page=page,
        page_size=page_size,
        source=source,
        target=target,
        keyword=keyword,
    )
    return PaginatedEdgesResponse(
        items=[EdgeListItem(**e) for e in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/edges", response_model=EdgeListItem)
def create_or_update_edge(payload: EdgeCreateRequest) -> EdgeListItem:
    store = get_graph_store()
    created_at = payload.created_at or date.today().isoformat()
    try:
        edge = store.upsert_edge(
            source=payload.source,
            target=payload.target,
            relation_type=payload.relation_type,
            weight=payload.weight,
            created_at=created_at,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        msg = exc.args[0] if exc.args else "关联用户不存在"
        raise HTTPException(status_code=404, detail=msg) from exc
    return EdgeListItem(**edge)


@router.delete("/edges", response_model=SimpleMessageResponse)
def delete_edge(
    source: str = Query(..., min_length=1),
    target: str = Query(..., min_length=1),
) -> SimpleMessageResponse:
    store = get_graph_store()
    ok = store.delete_edge(source=source, target=target)
    if not ok:
        raise HTTPException(status_code=404, detail=f"关系 '{source} -> {target}' 不存在")
    return SimpleMessageResponse(message="关系已删除")
