from __future__ import annotations

import time
from typing import Any, Literal, Optional

import networkx as nx
import numpy as np
from scipy import sparse
from sklearn.decomposition import TruncatedSVD
from sklearn.ensemble import IsolationForest
from sklearn.metrics import roc_auc_score
from sklearn.neighbors import LocalOutlierFactor
from sklearn.preprocessing import RobustScaler, StandardScaler

from app.engine.features import FEATURE_NAMES, compute_features_for_graph
from app.storage.base import BaseGraphStore

METHOD_META: dict[str, tuple[str, Literal["statistical", "machine_learning"]]] = {
    "zscore": ("多维统计 Z-Score", "statistical"),
    "lof": ("局部离群因子 (LOF)", "statistical"),
    "isolation_forest": ("孤立森林 (Isolation Forest)", "machine_learning"),
    "embedding_if": ("谱图拓扑嵌入 + 孤立森林", "machine_learning"),
}


def _minmax_normalize(raw_scores: np.ndarray) -> np.ndarray:
    """将任意算法的原始异常得分线性归一化到 [0, 1]，越大代表越异常。"""
    arr = np.nan_to_num(np.asarray(raw_scores, dtype=np.float64), nan=0.0, posinf=1.0, neginf=0.0)
    if arr.size == 0:
        return arr
    vmin = float(arr.min())
    vmax = float(arr.max())
    if vmax - vmin < 1e-12:
        return np.zeros_like(arr, dtype=np.float64)
    return (arr - vmin) / (vmax - vmin)


def _robust_standardize(matrix: np.ndarray) -> np.ndarray:
    """使用 RobustScaler + StandardScaler 对长尾拓扑特征做稳健标准化。"""
    if matrix.shape[0] <= 1:
        return np.zeros_like(matrix, dtype=np.float64)
    rob = RobustScaler().fit_transform(matrix)
    # 对 IQR=0 的退化列补充均值方差归一化保护
    std = StandardScaler().fit_transform(rob)
    return np.nan_to_num(std, nan=0.0, posinf=0.0, neginf=0.0)


def _build_structural_matrices(
    enriched_users: list[dict[str, Any]],
) -> tuple[np.ndarray, np.ndarray]:
    """构造统计基线特征矩阵 X_stat (6维) 与去冗余拓扑交互特征矩阵 X_ml (7维)。"""
    n = max(1, len(enriched_users))
    mean_deg = max(1.0, float(np.mean([float(u.get("degree", 0)) for u in enriched_users])))
    rows_stat: list[list[float]] = []
    rows_ml: list[list[float]] = []

    for u in enriched_users:
        deg = float(u.get("degree", 0))
        io_ratio = float(u.get("in_out_ratio", 1.0))
        ccoef = float(u.get("clustering_coef", 0.0))
        pr_scaled = float(u.get("pagerank", 0.0)) * n
        avg_nb = float(u.get("avg_neighbor_degree", 0.0))
        recip = float(u.get("reciprocity", 0.0))

        # PageRank 相对度数效率（消除真实大图中高声望正常大V的误报，同时凸显单向刷粉/抱团水军/随机机器号的权威度亏缺）
        rel_deg = (deg + 1.0) / (mean_deg + 1.0)
        pr_efficiency = np.log((pr_scaled + 0.05) / (rel_deg + 0.05))
        nb_deg_ratio = np.log((avg_nb + 1.0) / (deg + 1.0))

        rows_stat.append(
            [
                np.log1p(deg),
                np.log1p(io_ratio),
                ccoef,
                pr_scaled,
                np.log1p(avg_nb),
                recip,
            ]
        )
        rows_ml.append(
            [
                np.log1p(deg),
                np.log1p(io_ratio),
                ccoef,
                np.log1p(pr_scaled),
                pr_efficiency,
                nb_deg_ratio,
                recip,
            ]
        )

    x_stat = np.asarray(rows_stat, dtype=np.float64)
    x_ml = _robust_standardize(np.asarray(rows_ml, dtype=np.float64))
    return x_stat, x_ml


def _compute_spectral_embedding(
    dg: nx.DiGraph,
    node_order: list[str],
    dim: int = 8,
) -> np.ndarray:
    """基于归一化邻接矩阵提取 8 维谱图嵌入 (TruncatedSVD) 及多阶谱随机游走闭合能量特征。"""
    n = len(node_order)
    if n <= 3:
        return np.zeros((n, 1), dtype=np.float64)

    idx_map = {uid: i for i, uid in enumerate(node_order)}
    rows: list[int] = []
    cols: list[int] = []
    vals: list[float] = []

    for u, v, data in dg.edges(data=True):
        if u in idx_map and v in idx_map:
            i, j = idx_map[u], idx_map[v]
            w = float(data.get("weight", 1.0))
            rows.extend([i, j])
            cols.extend([j, i])
            vals.extend([w, w])

    adj_no_loop = sparse.coo_matrix((vals, (rows, cols)), shape=(n, n), dtype=np.float64).tocsr()
    deg0 = np.asarray(adj_no_loop.sum(axis=1)).ravel()
    inv_sqrt0 = np.where(deg0 > 0, 1.0 / np.sqrt(deg0), 0.0)
    norm_no_loop = sparse.diags(inv_sqrt0) @ adj_no_loop @ sparse.diags(inv_sqrt0)

    # 二阶与三阶谱游走对角回返概率: diag(S^2) 与 diag(S^3)，精准刻画水军局域子图谱密度与跨群零闭合
    s2 = norm_no_loop @ norm_no_loop
    diag_s2 = s2.diagonal().reshape(-1, 1)
    diag_s3 = s2.multiply(norm_no_loop).sum(axis=1).A.reshape(-1, 1) if hasattr(s2.multiply(norm_no_loop).sum(axis=1), "A") else np.asarray(s2.multiply(norm_no_loop).sum(axis=1)).reshape(-1, 1)

    # 带自环对称归一化邻接矩阵的 8 维 TruncatedSVD 谱嵌入
    norm_adj = norm_no_loop + sparse.eye(n, dtype=np.float64, format="csr") * 0.5
    n_comp = min(dim, max(1, n - 2))
    svd = TruncatedSVD(n_components=n_comp, random_state=42)
    emb = svd.fit_transform(norm_adj)

    # 邻域谱重构残差 ||U - S_0 @ U||_2（捕捉跨社群连接导致的谱空间高频跳变）
    smooth_residual = np.linalg.norm(emb - (norm_no_loop @ emb), axis=1, keepdims=True)
    emb_energy = np.linalg.norm(emb[:, 1:] if emb.shape[1] > 1 else emb, axis=1, keepdims=True)

    spec_summary = np.hstack([diag_s2, diag_s3, smooth_residual, emb_energy, emb[:, : min(4, emb.shape[1])]])
    return _robust_standardize(spec_summary)


def _score_zscore(x_stat: np.ndarray) -> np.ndarray:
    """统计基线：侧重度数与出入度失衡比的多维加权稳健 Z-Score。"""
    if x_stat.shape[0] <= 1:
        return np.zeros(x_stat.shape[0], dtype=np.float64)
    mean = np.mean(x_stat, axis=0)
    std = np.std(x_stat, axis=0)
    std = np.where(std < 1e-8, 1.0, std)
    z = np.abs((x_stat - mean) / std)
    # 侧重 degree 与 in_out_ratio 的经典统计离群权重
    weights = np.array([0.30, 0.36, 0.09, 0.08, 0.07, 0.10], dtype=np.float64)
    raw = np.sqrt(np.sum(weights * (z ** 2), axis=1))
    return _minmax_normalize(raw)


def _score_lof(x_ml: np.ndarray, contamination: float) -> np.ndarray:
    """局部密度方法：Local Outlier Factor (LOF)，自适应邻域规模防止同构异常团簇遮蔽效应。"""
    n = x_ml.shape[0]
    if n <= 2:
        return np.zeros(n, dtype=np.float64)
    expected_anom = int(round(n * contamination))
    n_neighbors = max(12, min(45, max(n // 18, int(expected_anom * 0.75) + 6)))
    n_neighbors = min(n_neighbors, n - 1)
    lof = LocalOutlierFactor(
        n_neighbors=max(1, n_neighbors),
        novelty=False,
        contamination=min(0.49, max(1e-3, contamination)),
    )
    lof.fit(x_ml)
    raw = -lof.negative_outlier_factor_
    return _minmax_normalize(raw)


def _score_isolation_forest(x_ml: np.ndarray, contamination: float) -> np.ndarray:
    """机器学习方法：基于全维拓扑结构特征的孤立森林 Isolation Forest。"""
    n = x_ml.shape[0]
    if n <= 2:
        return np.zeros(n, dtype=np.float64)
    clf = IsolationForest(
        n_estimators=200,
        contamination=min(0.49, max(1e-3, contamination)),
        random_state=42,
    )
    clf.fit(x_ml)
    raw = -clf.score_samples(x_ml)
    return _minmax_normalize(raw)


def _score_embedding_if(
    x_ml: np.ndarray,
    dg: nx.DiGraph,
    node_order: list[str],
    contamination: float,
) -> np.ndarray:
    """机器学习增强方法：6 维局部拓扑特征 + 8 维谱图拓扑嵌入 (TruncatedSVD Spectral Embedding) 双塔孤立森林融合。"""
    n = x_ml.shape[0]
    if n <= 2:
        return np.zeros(n, dtype=np.float64)
    eff_cont = min(0.49, max(1e-3, contamination))
    spec_feat = _compute_spectral_embedding(dg, node_order, dim=8)

    # 塔 1：局部结构交互孤立森林；塔 2：拼接全局谱图嵌入的联合孤立森林（避免高维谱特征稀释局部互关率分裂概率）
    clf_local = IsolationForest(n_estimators=200, contamination=eff_cont, random_state=42)
    clf_local.fit(x_ml)
    s_local = _minmax_normalize(-clf_local.score_samples(x_ml))

    x_joint = np.hstack([x_ml, spec_feat])
    clf_joint = IsolationForest(n_estimators=250, contamination=eff_cont, random_state=1024)
    clf_joint.fit(x_joint)
    s_joint = _minmax_normalize(-clf_joint.score_samples(x_joint))

    return _minmax_normalize(0.45 * s_local + 0.55 * s_joint)


def _top_k_predictions(scores: np.ndarray, contamination: float) -> np.ndarray:
    """按污染率 contamination 阈值将最高分的样本判定为预测异常 (1)，确保异常分排名与二值判定严格单调一致。"""
    n = scores.shape[0]
    if n == 0:
        return np.zeros(0, dtype=np.int32)
    k_pred = max(1, int(round(n * contamination)))
    if n > 1:
        k_pred = min(k_pred, n - 1)
    order = np.argsort(-scores, kind="mergesort")
    preds = np.zeros(n, dtype=np.int32)
    preds[order[:k_pred]] = 1
    return preds


def run_anomaly_detection(
    store: BaseGraphStore,
    methods: list[str],
    contamination: float = 0.06,
    primary_method: str = "isolation_forest",
    top_k: int = 50,
    write_back: bool = True,
) -> dict[str, Any]:
    """执行多算法异常检测、横向对比、分类型指标评估与结果写回。"""
    users, edges = store.export_all()
    if not users:
        raise ValueError("当前图数据库为空，请先导入图数据后再运行异常检测")

    # 保证 6 维拓扑结构特征最新并同步写回数据库
    enriched_users, feature_averages, dg = compute_features_for_graph(users, edges)
    store.batch_update_user_features(enriched_users)

    # 固定节点顺序以确保可复现性
    enriched_users.sort(key=lambda u: str(u["id"]))
    node_ids = [str(u["id"]) for u in enriched_users]
    n_total = len(enriched_users)

    # 校验并去重待执行方法，若 primary_method 未在列表中则使用列表首项作为主方法（或一并运行）
    ordered_methods: list[str] = []
    for m in methods:
        if m in METHOD_META and m not in ordered_methods:
            ordered_methods.append(m)
    if not ordered_methods:
        ordered_methods = ["zscore", "lof", "isolation_forest", "embedding_if"]

    eff_primary = primary_method if primary_method in ordered_methods else ordered_methods[0]

    y_true = np.asarray([1 if int(u.get("is_anomaly", 0) or 0) == 1 else 0 for u in enriched_users], dtype=np.int32)
    gt_anomalies = int(y_true.sum())
    has_ground_truth = gt_anomalies > 0
    anomaly_types = [str(u.get("anomaly_type") or "normal") for u in enriched_users]

    x_stat, x_ml = _build_structural_matrices(enriched_users)

    scores_by_method: dict[str, np.ndarray] = {}
    preds_by_method: dict[str, np.ndarray] = {}
    pred_id_sets: dict[str, set[str]] = {}
    method_results: list[dict[str, Any]] = []

    for m_name in ordered_methods:
        t0 = time.perf_counter()
        if m_name == "zscore":
            scores = _score_zscore(x_stat)
        elif m_name == "lof":
            scores = _score_lof(x_ml, contamination)
        elif m_name == "isolation_forest":
            scores = _score_isolation_forest(x_ml, contamination)
        elif m_name == "embedding_if":
            scores = _score_embedding_if(x_ml, dg, node_ids, contamination)
        else:
            continue
        runtime_ms = round(max(0.1, (time.perf_counter() - t0) * 1000.0), 2)

        y_pred = _top_k_predictions(scores, contamination)
        scores_by_method[m_name] = scores
        preds_by_method[m_name] = y_pred

        # 按该算法异常得分降序排列预测出的异常节点 ID
        pred_indices = [idx for idx in np.argsort(-scores, kind="mergesort") if y_pred[idx] == 1]
        predicted_ids = [node_ids[idx] for idx in pred_indices]
        pred_id_sets[m_name] = set(predicted_ids)

        label, category = METHOD_META[m_name]

        if has_ground_truth:
            tp = int(np.sum((y_pred == 1) & (y_true == 1)))
            fp = int(np.sum((y_pred == 1) & (y_true == 0)))
            fn = int(np.sum((y_pred == 0) & (y_true == 1)))
            precision: Optional[float] = round(tp / (tp + fp), 4) if (tp + fp) > 0 else 0.0
            recall: Optional[float] = round(tp / (tp + fn), 4) if (tp + fn) > 0 else 0.0
            f1: Optional[float] = (
                round(2.0 * precision * recall / (precision + recall), 4)
                if (precision + recall) > 0
                else 0.0
            )
            auc_val: Optional[float] = None
            if len(np.unique(y_true)) == 2:
                auc_val = round(float(roc_auc_score(y_true, scores)), 4)

            per_type_recall: Optional[dict[str, Optional[float]]] = {}
            for atype in ("spammer", "clique", "random_bot"):
                t_mask = np.asarray(
                    [(y_true[i] == 1 and anomaly_types[i] == atype) for i in range(n_total)],
                    dtype=bool,
                )
                t_total = int(t_mask.sum())
                if t_total > 0:
                    t_hit = int(np.sum((y_pred == 1) & t_mask))
                    per_type_recall[atype] = round(t_hit / float(t_total), 4)
                else:
                    per_type_recall[atype] = 0.0
        else:
            tp = None
            fp = None
            fn = None
            precision = None
            recall = None
            f1 = None
            auc_val = None
            per_type_recall = None

        method_results.append(
            {
                "method": m_name,
                "method_label": label,
                "category": category,
                "predicted_count": len(predicted_ids),
                "precision": precision,
                "recall": recall,
                "f1": f1,
                "auc": auc_val,
                "runtime_ms": runtime_ms,
                "tp": tp,
                "fp": fp,
                "fn": fn,
                "per_type_recall": per_type_recall,
                "predicted_ids": predicted_ids,
            }
        )

    # 计算多算法共识交集与两两 Jaccard 相似度
    sets_list = [pred_id_sets[m] for m in ordered_methods]
    consensus_set = set.intersection(*sets_list) if sets_list else set()
    primary_scores = scores_by_method[eff_primary]
    primary_preds = preds_by_method[eff_primary]
    id_to_idx = {uid: i for i, uid in enumerate(node_ids)}
    consensus_ids = sorted(consensus_set, key=lambda uid: (-float(primary_scores[id_to_idx[uid]]), uid))

    pairwise_jaccard: dict[str, float] = {}
    for i in range(len(ordered_methods)):
        for j in range(i + 1, len(ordered_methods)):
            m1, m2 = ordered_methods[i], ordered_methods[j]
            s1, s2 = pred_id_sets[m1], pred_id_sets[m2]
            union_cnt = len(s1 | s2)
            jacc = round(len(s1 & s2) / float(union_cnt), 4) if union_cnt > 0 else 1.0
            pairwise_jaccard[f"{m1}_vs_{m2}"] = jacc

    # 写回 primary_method 的 anomaly_score 与 predicted_anomaly
    if write_back:
        pred_updates = [
            {
                "id": node_ids[i],
                "anomaly_score": round(float(primary_scores[i]), 4),
                "predicted_anomaly": int(primary_preds[i]),
            }
            for i in range(n_total)
        ]
        store.batch_update_predictions(pred_updates)

    # 构造按 primary_method 异常得分降序的 Top-K 排行榜
    sorted_indices = np.argsort(-primary_scores, kind="mergesort")[: min(top_k, n_total)]
    rankings: list[dict[str, Any]] = []

    for rank_no, idx in enumerate(sorted_indices, start=1):
        u = enriched_users[int(idx)]
        pred_flag = int(primary_preds[idx])
        gt_flag = int(y_true[idx])
        if has_ground_truth:
            if pred_flag == 1 and gt_flag == 1:
                eval_tag = "TP"
            elif pred_flag == 1 and gt_flag == 0:
                eval_tag = "FP"
            elif pred_flag == 0 and gt_flag == 1:
                eval_tag = "FN"
            else:
                eval_tag = "TN"
        else:
            eval_tag = "PRED" if pred_flag == 1 else "NORMAL"

        m_scores = {
            m: round(float(scores_by_method[m][idx]), 4)
            for m in ordered_methods
        }

        rankings.append(
            {
                "rank": rank_no,
                "id": str(u["id"]),
                "username": str(u.get("username") or u["id"]),
                "nickname": str(u.get("nickname") or u["id"]),
                "department": str(u.get("department") or "未分组"),
                "anomaly_score": round(float(primary_scores[idx]), 4),
                "predicted_anomaly": pred_flag,
                "is_anomaly": gt_flag,
                "anomaly_type": str(u.get("anomaly_type") or ("normal" if gt_flag == 0 else "random_bot")),
                "eval_tag": eval_tag,
                "degree": int(u.get("degree", 0)),
                "in_degree": int(u.get("in_degree", 0)),
                "out_degree": int(u.get("out_degree", 0)),
                "in_out_ratio": round(float(u.get("in_out_ratio", 0.0)), 4),
                "clustering_coef": round(float(u.get("clustering_coef", 0.0)), 4),
                "pagerank": round(float(u.get("pagerank", 0.0)), 6),
                "avg_neighbor_degree": round(float(u.get("avg_neighbor_degree", 0.0)), 4),
                "reciprocity": round(float(u.get("reciprocity", 0.0)), 4),
                "method_scores": m_scores,
            }
        )

    return {
        "has_ground_truth": has_ground_truth,
        "total_nodes": n_total,
        "ground_truth_anomalies": gt_anomalies,
        "contamination": contamination,
        "primary_method": eff_primary,
        "feature_names": list(FEATURE_NAMES),
        "feature_averages": feature_averages,
        "method_results": method_results,
        "overlap_summary": {
            "consensus_count": len(consensus_ids),
            "consensus_ids": consensus_ids,
            "pairwise_jaccard": pairwise_jaccard,
        },
        "rankings": rankings,
    }
