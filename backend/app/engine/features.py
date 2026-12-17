from __future__ import annotations

import time
from typing import Any

import networkx as nx
import numpy as np

from app.storage.base import BaseGraphStore

FEATURE_NAMES: list[str] = [
    "degree",
    "in_out_ratio",
    "clustering_coef",
    "pagerank",
    "avg_neighbor_degree",
    "reciprocity",
]


def build_nx_digraph(
    users: list[dict[str, Any]],
    edges: list[dict[str, Any]],
) -> nx.DiGraph:
    """将节点与边列表构建为 NetworkX 有向图 DiGraph。"""
    dg = nx.DiGraph()
    for u in users:
        uid = str(u["id"])
        dg.add_node(uid)
    for e in edges:
        src = str(e["source"])
        dst = str(e["target"])
        if src != dst and src in dg and dst in dg:
            w = float(e.get("weight", 1.0) if e.get("weight") is not None else 1.0)
            dg.add_edge(src, dst, weight=max(0.01, w))
    return dg


def compute_features_for_graph(
    users: list[dict[str, Any]],
    edges: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, dict[str, float]], nx.DiGraph]:
    """计算全图所有节点的 6 维核心拓扑特征及分组均值。

    6 维核心特征：
    1. degree: 总度 = in_degree + out_degree
    2. in_out_ratio: 出入度失衡比 (out_degree + 1.0) / (in_degree + 1.0)
    3. clustering_coef: 无向化局部聚类系数 nx.clustering(UG)
    4. pagerank: 有向图 PageRank 中心性 nx.pagerank(DG, alpha=0.85)
    5. avg_neighbor_degree: 无向化邻居平均度 nx.average_neighbor_degree(UG)
    6. reciprocity: 节点级双向互关率 |N_in ∩ N_out| / |N_in ∪ N_out|
    """
    dg = build_nx_digraph(users, edges)
    n_nodes = dg.number_of_nodes()
    if n_nodes == 0:
        empty_avg = {
            "normal": {f: 0.0 for f in FEATURE_NAMES},
            "anomaly": {f: 0.0 for f in FEATURE_NAMES},
        }
        return [], empty_avg, dg

    ug = dg.to_undirected()
    clustering_map: dict[str, float] = nx.clustering(ug)
    avg_nb_deg_map: dict[str, float] = nx.average_neighbor_degree(ug)

    try:
        pagerank_map: dict[str, float] = nx.pagerank(dg, alpha=0.85, max_iter=150, tol=1.0e-6)
    except Exception:
        uniform_pr = 1.0 / float(n_nodes)
        pagerank_map = {uid: uniform_pr for uid in dg.nodes()}

    enriched_users: list[dict[str, Any]] = []
    normal_feats: list[list[float]] = []
    anomaly_feats: list[list[float]] = []

    for u in users:
        uid = str(u["id"])
        in_deg = int(dg.in_degree(uid))
        out_deg = int(dg.out_degree(uid))
        total_deg = in_deg + out_deg
        io_ratio = (out_deg + 1.0) / (in_deg + 1.0)
        ccoef = float(clustering_map.get(uid, 0.0))
        pr = float(pagerank_map.get(uid, 0.0))
        avg_nb = float(avg_nb_deg_map.get(uid, 0.0))

        out_nbs = set(dg.successors(uid))
        in_nbs = set(dg.predecessors(uid))
        union_nbs = out_nbs | in_nbs
        recip = (len(out_nbs & in_nbs) / float(len(union_nbs))) if union_nbs else 0.0

        updated = dict(u)
        updated["degree"] = total_deg
        updated["in_degree"] = in_deg
        updated["out_degree"] = out_deg
        updated["in_out_ratio"] = round(io_ratio, 4)
        updated["clustering_coef"] = round(ccoef, 4)
        updated["pagerank"] = round(pr, 6)
        updated["avg_neighbor_degree"] = round(avg_nb, 4)
        updated["reciprocity"] = round(recip, 4)
        enriched_users.append(updated)

        vec = [float(total_deg), io_ratio, ccoef, pr, avg_nb, recip]
        if int(u.get("is_anomaly", 0) or 0) == 1:
            anomaly_feats.append(vec)
        else:
            normal_feats.append(vec)

    def _summarize(rows: list[list[float]]) -> dict[str, float]:
        if not rows:
            return {f: 0.0 for f in FEATURE_NAMES}
        arr = np.asarray(rows, dtype=np.float64).mean(axis=0)
        return {
            fname: round(float(arr[idx]), 6 if fname == "pagerank" else 4)
            for idx, fname in enumerate(FEATURE_NAMES)
        }

    feature_averages = {
        "normal": _summarize(normal_feats),
        "anomaly": _summarize(anomaly_feats),
    }
    return enriched_users, feature_averages, dg


def extract_and_persist_features(store: BaseGraphStore) -> dict[str, Any]:
    """从图存储导出全图，提取 6 维拓扑特征并批量写回节点属性。"""
    t0 = time.perf_counter()
    users, edges = store.export_all()
    enriched_users, feature_averages, _ = compute_features_for_graph(users, edges)
    if enriched_users:
        store.batch_update_user_features(enriched_users)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {
        "message": "图结构特征提取完成",
        "node_count": len(enriched_users),
        "feature_names": list(FEATURE_NAMES),
        "elapsed_ms": max(0.1, elapsed_ms),
        "feature_averages": feature_averages,
    }
