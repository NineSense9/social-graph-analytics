from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Literal, Optional


def normalize_user_node(
    raw: dict[str, Any],
    role: str = "normal",
    hop_distance: int = 0,
) -> dict[str, Any]:
    """将数据库或内存中的节点字典规整为符合 API 契约的 GraphNode 结构。"""
    uid = str(raw.get("id", ""))
    is_anom = 1 if int(raw.get("is_anomaly", 0) or 0) == 1 else 0
    anom_type = str(raw.get("anomaly_type") or ("normal" if is_anom == 0 else "random_bot"))
    if is_anom == 0:
        anom_type = "normal"

    in_deg = int(raw.get("in_degree", 0) or 0)
    out_deg = int(raw.get("out_degree", 0) or 0)
    deg = int(raw.get("degree", in_deg + out_deg) or 0)

    return {
        "id": uid,
        "username": str(raw.get("username") or uid),
        "nickname": str(raw.get("nickname") or uid),
        "department": str(raw.get("department") or "未分组"),
        "bio": str(raw.get("bio") if raw.get("bio") is not None else ""),
        "account_age_days": int(raw.get("account_age_days", 365) if raw.get("account_age_days") is not None else 365),
        "post_count": int(raw.get("post_count", 20) if raw.get("post_count") is not None else 20),
        "is_anomaly": is_anom,
        "anomaly_type": anom_type,
        "degree": deg,
        "in_degree": in_deg,
        "out_degree": out_deg,
        "in_out_ratio": round(float(raw.get("in_out_ratio", 0.0) or 0.0), 4),
        "clustering_coef": round(float(raw.get("clustering_coef", 0.0) or 0.0), 4),
        "pagerank": round(float(raw.get("pagerank", 0.0) or 0.0), 6),
        "avg_neighbor_degree": round(float(raw.get("avg_neighbor_degree", 0.0) or 0.0), 4),
        "reciprocity": round(float(raw.get("reciprocity", 0.0) or 0.0), 4),
        "anomaly_score": round(float(raw.get("anomaly_score", 0.0) or 0.0), 4),
        "predicted_anomaly": 1 if int(raw.get("predicted_anomaly", 0) or 0) == 1 else 0,
        "hop_distance": int(hop_distance),
        "role": role,
    }


def normalize_graph_edge(
    raw: dict[str, Any],
    is_highlighted: bool = False,
) -> dict[str, Any]:
    """规整为符合 API 契约的 GraphEdge 结构。"""
    src = str(raw["source"])
    dst = str(raw["target"])
    return {
        "id": f"{src}->{dst}",
        "source": src,
        "target": dst,
        "relation_type": str(raw.get("relation_type") or "FOLLOWS"),
        "weight": round(float(raw.get("weight", 1.0) if raw.get("weight") is not None else 1.0), 4),
        "created_at": str(raw.get("created_at") or "2026-01-01"),
        "is_highlighted": bool(is_highlighted),
    }


def build_graph_data(
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
    query_time_ms: float,
    total_nodes_in_db: int,
    total_edges_in_db: int,
    truncated: bool = False,
    path_node_ids: Optional[list[str]] = None,
    highlight_node_ids: Optional[list[str]] = None,
    hop_length: Optional[int] = None,
    summary: Optional[str] = None,
) -> dict[str, Any]:
    """统一组装 GraphData 响应字典。"""
    ret_n = len(nodes)
    ret_e = len(edges)
    if summary is None:
        summary = f"共返回 {ret_n} 个节点与 {ret_e} 条关系"
        if truncated:
            summary += f"（全图共 {total_nodes_in_db} 个节点，已按上限采样）"

    return {
        "nodes": nodes,
        "edges": edges,
        "meta": {
            "query_time_ms": round(max(0.01, query_time_ms), 2),
            "total_nodes_in_db": int(total_nodes_in_db),
            "total_edges_in_db": int(total_edges_in_db),
            "returned_nodes": ret_n,
            "returned_edges": ret_e,
            "truncated": bool(truncated),
            "path_node_ids": list(path_node_ids or []),
            "highlight_node_ids": list(highlight_node_ids or []),
            "hop_length": hop_length,
            "summary": summary,
        },
    }


class BaseGraphStore(ABC):
    """图存储引擎统一抽象基类（Neo4j 5 与内存图双擎同构接口）。"""

    storage_mode: Literal["neo4j", "memory_fallback"]

    @abstractmethod
    def is_connected(self) -> bool:
        ...

    @abstractmethod
    def get_counts(self) -> dict[str, int]:
        ...

    @abstractmethod
    def get_stats(self) -> dict[str, Any]:
        ...

    @abstractmethod
    def clear_all(self) -> None:
        ...

    @abstractmethod
    def bulk_import(
        self,
        users: list[dict[str, Any]],
        edges: list[dict[str, Any]],
        clear_existing: bool = False,
    ) -> dict[str, int]:
        ...

    @abstractmethod
    def export_all(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        ...

    @abstractmethod
    def batch_update_user_features(self, updates: list[dict[str, Any]]) -> None:
        ...

    @abstractmethod
    def batch_update_predictions(self, updates: list[dict[str, Any]]) -> None:
        ...

    @abstractmethod
    def get_subgraph(
        self,
        limit: int = 250,
        department: str = "",
        prioritize_anomalies: bool = True,
    ) -> dict[str, Any]:
        ...

    @abstractmethod
    def list_users(
        self,
        page: int = 1,
        page_size: int = 15,
        keyword: str = "",
        department: str = "",
        anomaly_filter: str = "all",
    ) -> tuple[list[dict[str, Any]], int]:
        ...

    @abstractmethod
    def get_user(self, user_id: str) -> Optional[dict[str, Any]]:
        ...

    @abstractmethod
    def get_user_detail(self, user_id: str) -> Optional[dict[str, Any]]:
        ...

    @abstractmethod
    def create_user(self, user_data: dict[str, Any]) -> dict[str, Any]:
        ...

    @abstractmethod
    def update_user(self, user_id: str, updates: dict[str, Any]) -> Optional[dict[str, Any]]:
        ...

    @abstractmethod
    def delete_user(self, user_id: str) -> bool:
        ...

    @abstractmethod
    def list_edges(
        self,
        page: int = 1,
        page_size: int = 15,
        source: str = "",
        target: str = "",
        keyword: str = "",
    ) -> tuple[list[dict[str, Any]], int]:
        ...

    @abstractmethod
    def upsert_edge(
        self,
        source: str,
        target: str,
        relation_type: str = "FOLLOWS",
        weight: float = 1.0,
        created_at: str = "2026-01-01",
    ) -> dict[str, Any]:
        ...

    @abstractmethod
    def delete_edge(self, source: str, target: str) -> bool:
        ...

    @abstractmethod
    def query_friends(
        self,
        user_id: str,
        direction: str = "all",
    ) -> Optional[dict[str, Any]]:
        ...

    @abstractmethod
    def query_common_friends(
        self,
        user_a: str,
        user_b: str,
    ) -> dict[str, Any]:
        ...

    @abstractmethod
    def query_shortest_path(
        self,
        user_a: str,
        user_b: str,
        max_hops: int = 8,
        directed: bool = False,
    ) -> dict[str, Any]:
        ...

    @abstractmethod
    def query_n_hop(
        self,
        user_id: str,
        hops: int = 2,
        limit: int = 250,
    ) -> Optional[dict[str, Any]]:
        ...
