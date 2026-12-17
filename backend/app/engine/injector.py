from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Any

import numpy as np

from app.csv_utils import make_default_user_dict
from app.engine.features import extract_and_persist_features
from app.storage.base import BaseGraphStore


def _allocate_counts(
    total: int,
    w_spam: float,
    w_clique: float,
    w_bot: float,
) -> dict[str, int]:
    """采用最大余额法将总注入节点数精确分配到三类异常模式。"""
    w_sum = w_spam + w_clique + w_bot
    if w_sum <= 0:
        w_spam, w_clique, w_bot = 0.4, 0.35, 0.25
        w_sum = 1.0

    weights = {
        "spammer": w_spam / w_sum,
        "clique": w_clique / w_sum,
        "random_bot": w_bot / w_sum,
    }
    raw = {k: total * v for k, v in weights.items()}
    floors = {k: int(np.floor(val)) for k, val in raw.items()}
    remainder = total - sum(floors.values())

    order = sorted(raw.keys(), key=lambda k: (raw[k] - floors[k], weights[k]), reverse=True)
    for i in range(remainder):
        floors[order[i]] += 1
    return floors


def _next_unique_id(prefix: str, start_idx: int, used_ids: set[str]) -> tuple[str, int]:
    idx = start_idx
    while True:
        cand = f"{prefix}_{idx:02d}"
        idx += 1
        if cand not in used_ids:
            used_ids.add(cand)
            return cand, idx


def inject_anomalies_online(
    store: BaseGraphStore,
    ratio: float = 0.06,
    spammer_weight: float = 0.4,
    clique_weight: float = 0.35,
    random_bot_weight: float = 0.25,
    seed: int = 42,
) -> dict[str, Any]:
    """在当前图数据库基础上在线注入三类典型结构异常节点与关联边：
    1. spammer: 单向高频关注大量正常用户的刷粉营销号（高出度、高出入度失衡比、极低互关率）
    2. clique: 内部全连接双向互关的水军抱团团伙（参考 PyGOD gen_structural_outlier，局部聚类系数接近 1.0）
    3. random_bot: 跨院系/跨社群无三角闭合随机建边的机器账号（聚类系数趋近 0、破坏社群同质性）
    """
    existing_users, existing_edges = store.export_all()
    if not existing_users:
        raise ValueError("当前图数据库为空，请先加载预置数据集或导入 CSV 数据后再执行异常注入")

    rng = np.random.default_rng(seed)
    used_ids: set[str] = {str(u["id"]) for u in existing_users}
    existing_edge_set: set[tuple[str, str]] = {(str(e["source"]), str(e["target"])) for e in existing_edges}

    normal_pool = [str(u["id"]) for u in existing_users if int(u.get("is_anomaly", 0) or 0) == 0]
    if not normal_pool:
        normal_pool = [str(u["id"]) for u in existing_users]

    dept_buckets: dict[str, list[str]] = defaultdict(list)
    for u in existing_users:
        uid = str(u["id"])
        if uid in normal_pool:
            dept_buckets[str(u.get("department") or "未分组")].append(uid)

    base_n = len(normal_pool)
    total_inject = max(1, int(round(base_n * ratio)))
    breakdown = _allocate_counts(total_inject, spammer_weight, clique_weight, random_bot_weight)

    new_users: list[dict[str, Any]] = []
    new_edges: list[dict[str, Any]] = []
    today_str = date.today().isoformat()

    def _add_edge(src: str, dst: str, weight: float = 1.0) -> None:
        if src == dst or (src, dst) in existing_edge_set:
            return
        existing_edge_set.add((src, dst))
        new_edges.append(
            {
                "source": src,
                "target": dst,
                "relation_type": "FOLLOWS",
                "weight": round(weight, 2),
                "created_at": today_str,
            }
        )

    n_pool = len(normal_pool)

    # 1) 注入 Spammer（刷粉推广大号）
    spam_idx = 1
    for _ in range(breakdown["spammer"]):
        uid, spam_idx = _next_unique_id("U_SPAM", spam_idx, used_ids)
        seq_no = spam_idx - 1
        u = make_default_user_dict(uid)
        u.update(
            {
                "username": f"spam_bot_{seq_no:02d}",
                "nickname": f"刷粉推广号{seq_no:02d}",
                "department": "异常注入组",
                "bio": "商务推广引流互粉合作私信",
                "account_age_days": int(rng.integers(5, 30)),
                "post_count": int(rng.integers(200, 520)),
                "is_anomaly": 1,
                "anomaly_type": "spammer",
            }
        )
        new_users.append(u)

        low_out = min(n_pool, max(6, int(n_pool * 0.16)))
        high_out = min(n_pool, max(low_out + 1, int(n_pool * 0.30)))
        out_k = min(n_pool, int(rng.integers(low_out, high_out + 1)))
        targets = rng.choice(normal_pool, size=out_k, replace=False)
        for tid in targets:
            _add_edge(uid, str(tid), weight=1.0)

        # 极少数被欺骗回关的普通用户 (0~2 个)
        back_k = min(len(targets), int(rng.integers(0, 3)))
        if back_k > 0:
            for tid in targets[:back_k]:
                _add_edge(str(tid), uid, weight=0.5)

    # 2) 注入 Clique（高密全连接互关水军团伙）
    n_clique = breakdown["clique"]
    clique_ids: list[str] = []
    clq_idx = 1
    for _ in range(n_clique):
        uid, clq_idx = _next_unique_id("U_CLQ", clq_idx, used_ids)
        seq_no = clq_idx - 1
        u = make_default_user_dict(uid)
        u.update(
            {
                "username": f"clique_navy_{seq_no:02d}",
                "nickname": f"水军团伙号{seq_no:02d}",
                "department": "异常注入组",
                "bio": "矩阵账号互关互赞控评",
                "account_age_days": int(rng.integers(12, 45)),
                "post_count": int(rng.integers(80, 180)),
                "is_anomaly": 1,
                "anomaly_type": "clique",
            }
        )
        new_users.append(u)
        clique_ids.append(uid)

    if clique_ids:
        # 将水军节点划分为规模 5~9 的全连接双向 Clique 团伙
        group_size = 6
        groups: list[list[str]] = []
        idx = 0
        while idx < len(clique_ids):
            rem = len(clique_ids) - idx
            if rem < group_size + 3:
                groups.append(clique_ids[idx:])
                break
            groups.append(clique_ids[idx : idx + group_size])
            idx += group_size

        for grp in groups:
            if len(grp) >= 2:
                for a in grp:
                    for b in grp:
                        if a != b:
                            _add_edge(a, b, weight=2.0)
            else:
                # 若仅分配到 1 个 clique 节点，与 3 个现有节点构成局部闭合小团伙以保持结构特征
                anchors = rng.choice(normal_pool, size=min(3, n_pool), replace=False)
                for anc in anchors:
                    _add_edge(grp[0], str(anc), weight=2.0)
                    _add_edge(str(anc), grp[0], weight=2.0)

            # 仅由团伙头目伸出 1 条伪装边挂载到主连通分量，保证水军内部聚类系数保持 ~1.0 且全图连通
            anchor_target = str(rng.choice(normal_pool))
            _add_edge(grp[0], anchor_target, weight=0.5)

    # 3) 注入 Random Bot（跨社群随机扰动机器号）
    dept_names = list(dept_buckets.keys())
    bot_idx = 1
    for _ in range(breakdown["random_bot"]):
        uid, bot_idx = _next_unique_id("U_BOT", bot_idx, used_ids)
        seq_no = bot_idx - 1
        u = make_default_user_dict(uid)
        u.update(
            {
                "username": f"random_bot_{seq_no:02d}",
                "nickname": f"跨群随机号{seq_no:02d}",
                "department": "异常注入组",
                "bio": "自动爬虫随机探测脚本账号",
                "account_age_days": int(rng.integers(2, 20)),
                "post_count": int(rng.integers(1, 12)),
                "is_anomaly": 1,
                "anomaly_type": "random_bot",
            }
        )
        new_users.append(u)

        # 跨不同社群轮询抽样互不相邻的目标，使其局部聚类系数与互关率均趋近于 0
        bot_deg = min(n_pool, max(5, min(22, int(rng.integers(12, 23)))))
        chosen: list[str] = []
        chosen_set: set[str] = set()
        shuffled_depts = list(dept_names)
        rng.shuffle(shuffled_depts)

        round_no = 0
        while len(chosen) < bot_deg and round_no < bot_deg + 5:
            dname = shuffled_depts[round_no % len(shuffled_depts)]
            round_no += 1
            pool_d = dept_buckets[dname]
            cand = str(rng.choice(pool_d))
            if cand in chosen_set:
                continue
            # 尽量避免与已选目标存在边，确保零三角闭合
            has_triangle = any(
                (cand, prev) in existing_edge_set or (prev, cand) in existing_edge_set
                for prev in chosen
            )
            if not has_triangle or round_no > bot_deg:
                chosen.append(cand)
                chosen_set.add(cand)

        if len(chosen) < bot_deg:
            extra = [pid for pid in normal_pool if pid not in chosen_set]
            if extra:
                take = min(len(extra), bot_deg - len(chosen))
                for pid in rng.choice(extra, size=take, replace=False):
                    chosen.append(str(pid))

        for tid in chosen:
            _add_edge(uid, tid, weight=1.0)

    # 写入图存储并自动刷新全图 6 维拓扑特征
    store.bulk_import(new_users, new_edges, clear_existing=False)
    extract_and_persist_features(store)
    counts = store.get_counts()

    return {
        "message": f"成功注入 {len(new_users)} 个异常节点及 {len(new_edges)} 条异常关联边",
        "injected_nodes": len(new_users),
        "injected_edges": len(new_edges),
        "breakdown": breakdown,
        "total_nodes": counts["node_count"],
        "total_anomalies": counts["anomaly_count"],
    }
