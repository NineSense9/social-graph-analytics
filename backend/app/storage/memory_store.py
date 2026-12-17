from __future__ import annotations

import threading
import time
from collections import Counter, deque
from typing import Any, Literal, Optional

import networkx as nx

from app.csv_utils import make_default_user_dict
from app.storage.base import (
    BaseGraphStore,
    build_graph_data,
    normalize_graph_edge,
    normalize_user_node,
)


class MemoryGraphStore(BaseGraphStore):
    """基于内存字典与 NetworkX 的高可用回退图存储层（与 Neo4jGraphStore 接口 100% 同构）。"""

    storage_mode: Literal["neo4j", "memory_fallback"] = "memory_fallback"

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._users: dict[str, dict[str, Any]] = {}
        self._edges: dict[tuple[str, str], dict[str, Any]] = {}
        self._out_adj: dict[str, set[str]] = {}
        self._in_adj: dict[str, set[str]] = {}

    def is_connected(self) -> bool:
        return False

    def _refresh_local_degree(self, uid: str) -> None:
        u = self._users.get(uid)
        if not u:
            return
        in_deg = len(self._in_adj.get(uid, ()))
        out_deg = len(self._out_adj.get(uid, ()))
        u["in_degree"] = in_deg
        u["out_degree"] = out_deg
        u["degree"] = in_deg + out_deg
        u["in_out_ratio"] = round((out_deg + 1.0) / (in_deg + 1.0), 4)
        all_nb = self._in_adj.get(uid, set()) | self._out_adj.get(uid, set())
        mutual_nb = self._in_adj.get(uid, set()) & self._out_adj.get(uid, set())
        u["reciprocity"] = round(len(mutual_nb) / len(all_nb), 4) if all_nb else 0.0

    def get_counts(self) -> dict[str, int]:
        with self._lock:
            node_count = len(self._users)
            edge_count = len(self._edges)
            anomaly_count = sum(1 for u in self._users.values() if int(u.get("is_anomaly", 0) or 0) == 1)
            pred_count = sum(1 for u in self._users.values() if int(u.get("predicted_anomaly", 0) or 0) == 1)
            return {
                "node_count": node_count,
                "edge_count": edge_count,
                "anomaly_count": anomaly_count,
                "predicted_anomaly_count": pred_count,
            }

    def get_stats(self) -> dict[str, Any]:
        with self._lock:
            n = len(self._users)
            m = len(self._edges)
            anomaly_count = 0
            pred_count = 0
            dept_counter: Counter[str] = Counter()
            breakdown = {"normal": 0, "spammer": 0, "clique": 0, "random_bot": 0}

            for u in self._users.values():
                dept = str(u.get("department") or "未分组")
                dept_counter[dept] += 1
                is_anom = int(u.get("is_anomaly", 0) or 0) == 1
                if is_anom:
                    anomaly_count += 1
                    atype = str(u.get("anomaly_type") or "random_bot")
                    if atype in ("spammer", "clique", "random_bot"):
                        breakdown[atype] += 1
                    else:
                        breakdown["random_bot"] += 1
                else:
                    breakdown["normal"] += 1

                if int(u.get("predicted_anomaly", 0) or 0) == 1:
                    pred_count += 1

            avg_degree = round((2.0 * m) / n, 2) if n > 0 else 0.0
            density = round(m / (n * (n - 1)), 4) if n > 1 else 0.0
            departments = [
                {"name": name, "count": cnt}
                for name, cnt in sorted(dept_counter.items(), key=lambda x: (-x[1], x[0]))
            ]
            return {
                "node_count": n,
                "edge_count": m,
                "anomaly_count": anomaly_count,
                "predicted_anomaly_count": pred_count,
                "avg_degree": avg_degree,
                "density": density,
                "departments": departments,
                "anomaly_breakdown": breakdown,
            }

    def clear_all(self) -> None:
        with self._lock:
            self._users.clear()
            self._edges.clear()
            self._out_adj.clear()
            self._in_adj.clear()

    def bulk_import(
        self,
        users: list[dict[str, Any]],
        edges: list[dict[str, Any]],
        clear_existing: bool = False,
    ) -> dict[str, int]:
        with self._lock:
            if clear_existing:
                self.clear_all()

            for u in users:
                uid = str(u["id"]).strip()
                if not uid:
                    continue
                if uid in self._users:
                    self._users[uid].update(u)
                else:
                    base = make_default_user_dict(uid)
                    base.update(u)
                    self._users[uid] = base
                self._out_adj.setdefault(uid, set())
                self._in_adj.setdefault(uid, set())

            imported_edges = 0
            for e in edges:
                src = str(e["source"]).strip()
                dst = str(e["target"]).strip()
                if not src or not dst or src == dst:
                    continue
                for ep in (src, dst):
                    if ep not in self._users:
                        self._users[ep] = make_default_user_dict(ep)
                        self._out_adj.setdefault(ep, set())
                        self._in_adj.setdefault(ep, set())

                self._edges[(src, dst)] = {
                    "source": src,
                    "target": dst,
                    "relation_type": str(e.get("relation_type") or "FOLLOWS"),
                    "weight": float(e.get("weight", 1.0) if e.get("weight") is not None else 1.0),
                    "created_at": str(e.get("created_at") or "2026-01-01"),
                }
                self._out_adj[src].add(dst)
                self._in_adj[dst].add(src)
                imported_edges += 1

            for uid in self._users:
                self._refresh_local_degree(uid)

            counts = self.get_counts()
            return {
                "imported_nodes": counts["node_count"],
                "imported_edges": counts["edge_count"],
                "anomaly_count": counts["anomaly_count"],
            }

    def export_all(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        with self._lock:
            users = [dict(u) for u in self._users.values()]
            edges = [dict(e) for e in self._edges.values()]
            return users, edges

    def batch_update_user_features(self, updates: list[dict[str, Any]]) -> None:
        feature_keys = (
            "degree",
            "in_degree",
            "out_degree",
            "in_out_ratio",
            "clustering_coef",
            "pagerank",
            "avg_neighbor_degree",
            "reciprocity",
        )
        with self._lock:
            for item in updates:
                uid = str(item.get("id", ""))
                u = self._users.get(uid)
                if not u:
                    continue
                for k in feature_keys:
                    if k in item:
                        u[k] = item[k]

    def batch_update_predictions(self, updates: list[dict[str, Any]]) -> None:
        with self._lock:
            for item in updates:
                uid = str(item.get("id", ""))
                u = self._users.get(uid)
                if not u:
                    continue
                if "anomaly_score" in item:
                    u["anomaly_score"] = float(item["anomaly_score"])
                if "predicted_anomaly" in item:
                    u["predicted_anomaly"] = int(item["predicted_anomaly"])

    def get_subgraph(
        self,
        limit: int = 250,
        department: str = "",
        prioritize_anomalies: bool = True,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        dept_filter = department.strip()
        with self._lock:
            total_n = len(self._users)
            total_e = len(self._edges)

            candidates = [
                u for u in self._users.values()
                if not dept_filter or str(u.get("department") or "未分组") == dept_filter
            ]

            truncated = len(candidates) > limit
            if not truncated:
                selected_ids = [u["id"] for u in sorted(candidates, key=lambda x: (-int(x.get("degree", 0)), x["id"]))]
            else:
                cand_id_set = {u["id"] for u in candidates}
                selected_ids = []
                seen: set[str] = set()

                if prioritize_anomalies:
                    anom_nodes = sorted(
                        [
                            u for u in candidates
                            if int(u.get("is_anomaly", 0) or 0) == 1 or int(u.get("predicted_anomaly", 0) or 0) == 1
                        ],
                        key=lambda x: (-float(x.get("anomaly_score", 0.0)), -int(x.get("degree", 0)), x["id"]),
                    )
                    for u in anom_nodes:
                        if len(selected_ids) >= limit:
                            break
                        selected_ids.append(u["id"])
                        seen.add(u["id"])

                    # 补充异常节点的少量直接邻居，保证星型/团伙拓扑边在采样图中可见
                    neighbor_cap = min(limit, max(len(selected_ids), int(limit * 0.7)))
                    for aid in list(selected_ids):
                        if len(selected_ids) >= neighbor_cap:
                            break
                        nbs = sorted(
                            (self._out_adj.get(aid, set()) | self._in_adj.get(aid, set())) & cand_id_set
                        )
                        for nb_id in nbs[:3]:
                            if len(selected_ids) >= neighbor_cap:
                                break
                            if nb_id not in seen:
                                seen.add(nb_id)
                                selected_ids.append(nb_id)

                rest_sorted = sorted(
                    candidates,
                    key=lambda x: (-int(x.get("degree", 0)), x["id"]),
                )
                for u in rest_sorted:
                    if len(selected_ids) >= limit:
                        break
                    if u["id"] not in seen:
                        seen.add(u["id"])
                        selected_ids.append(u["id"])

            selected_set = set(selected_ids)
            nodes_out = [normalize_user_node(self._users[uid]) for uid in selected_ids]
            edges_out = [
                normalize_graph_edge(e)
                for (src, dst), e in self._edges.items()
                if src in selected_set and dst in selected_set
            ]

        elapsed = (time.perf_counter() - t0) * 1000.0
        return build_graph_data(
            nodes=nodes_out,
            edges=edges_out,
            query_time_ms=elapsed,
            total_nodes_in_db=total_n,
            total_edges_in_db=total_e,
            truncated=truncated,
        )

    def list_users(
        self,
        page: int = 1,
        page_size: int = 15,
        keyword: str = "",
        department: str = "",
        anomaly_filter: str = "all",
    ) -> tuple[list[dict[str, Any]], int]:
        kw = keyword.strip().lower()
        dept = department.strip()
        with self._lock:
            filtered: list[dict[str, Any]] = []
            for u in self._users.values():
                if dept and str(u.get("department") or "未分组") != dept:
                    continue
                if anomaly_filter == "gt_anomaly" and int(u.get("is_anomaly", 0) or 0) != 1:
                    continue
                if anomaly_filter == "pred_anomaly" and int(u.get("predicted_anomaly", 0) or 0) != 1:
                    continue
                if anomaly_filter == "normal" and int(u.get("is_anomaly", 0) or 0) != 0:
                    continue
                if kw:
                    haystack = f"{u.get('id', '')} {u.get('username', '')} {u.get('nickname', '')} {u.get('bio', '')}".lower()
                    if kw not in haystack:
                        continue
                filtered.append(u)

            filtered.sort(
                key=lambda x: (
                    -int(x.get("is_anomaly", 0) or 0),
                    -float(x.get("anomaly_score", 0.0) or 0.0),
                    -int(x.get("degree", 0) or 0),
                    str(x.get("id", "")),
                )
            )
            total = len(filtered)
            start = max(0, (page - 1) * page_size)
            slice_items = [normalize_user_node(u) for u in filtered[start : start + page_size]]
            return slice_items, total

    def get_user(self, user_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            u = self._users.get(user_id)
            return normalize_user_node(u) if u else None

    def get_user_detail(self, user_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            u = self._users.get(user_id)
            if not u:
                return None
            out_ids = sorted(self._out_adj.get(user_id, set()))
            in_ids = sorted(self._in_adj.get(user_id, set()))
            out_set = set(out_ids)
            in_set = set(in_ids)
            mutual_set = out_set & in_set

            following = []
            for tid in out_ids:
                tu = self._users.get(tid)
                if tu:
                    following.append(
                        {
                            "id": tid,
                            "nickname": str(tu.get("nickname") or tid),
                            "department": str(tu.get("department") or "未分组"),
                            "is_mutual": tid in mutual_set,
                        }
                    )
            followers = []
            for sid in in_ids:
                su = self._users.get(sid)
                if su:
                    followers.append(
                        {
                            "id": sid,
                            "nickname": str(su.get("nickname") or sid),
                            "department": str(su.get("department") or "未分组"),
                            "is_mutual": sid in mutual_set,
                        }
                    )
            return {
                "user": normalize_user_node(u),
                "following": following,
                "followers": followers,
                "mutual_count": len(mutual_set),
            }

    def create_user(self, user_data: dict[str, Any]) -> dict[str, Any]:
        uid = str(user_data["id"]).strip()
        if not uid:
            raise ValueError("用户 ID 不能为空")
        with self._lock:
            if uid in self._users:
                raise ValueError(f"用户 ID '{uid}' 已存在")
            node = make_default_user_dict(uid)
            node["username"] = str(user_data.get("username") or uid)
            node["nickname"] = str(user_data.get("nickname") or uid)
            node["department"] = str(user_data.get("department") or "未分组")
            node["bio"] = str(user_data.get("bio") if user_data.get("bio") is not None else "")
            node["account_age_days"] = int(user_data.get("account_age_days", 365))
            node["post_count"] = int(user_data.get("post_count", 20))
            is_anom = 1 if int(user_data.get("is_anomaly", 0) or 0) == 1 else 0
            atype = str(user_data.get("anomaly_type") or ("normal" if is_anom == 0 else "random_bot"))
            if is_anom == 0:
                atype = "normal"
            node["is_anomaly"] = is_anom
            node["anomaly_type"] = atype
            node["in_out_ratio"] = 1.0

            self._users[uid] = node
            self._out_adj[uid] = set()
            self._in_adj[uid] = set()
            return normalize_user_node(node)

    def update_user(self, user_id: str, updates: dict[str, Any]) -> Optional[dict[str, Any]]:
        with self._lock:
            u = self._users.get(user_id)
            if not u:
                return None
            allowed = (
                "username",
                "nickname",
                "department",
                "bio",
                "account_age_days",
                "post_count",
                "is_anomaly",
                "anomaly_type",
            )
            for k in allowed:
                if k in updates and updates[k] is not None:
                    u[k] = updates[k]
            if int(u.get("is_anomaly", 0) or 0) == 0:
                u["anomaly_type"] = "normal"
            elif u.get("anomaly_type") == "normal":
                u["anomaly_type"] = "random_bot"
            return normalize_user_node(u)

    def delete_user(self, user_id: str) -> bool:
        with self._lock:
            if user_id not in self._users:
                return False
            affected = set(self._out_adj.get(user_id, set())) | set(self._in_adj.get(user_id, set()))
            for dst in list(self._out_adj.get(user_id, set())):
                self._edges.pop((user_id, dst), None)
                if dst in self._in_adj:
                    self._in_adj[dst].discard(user_id)
            for src in list(self._in_adj.get(user_id, set())):
                self._edges.pop((src, user_id), None)
                if src in self._out_adj:
                    self._out_adj[src].discard(user_id)

            self._out_adj.pop(user_id, None)
            self._in_adj.pop(user_id, None)
            self._users.pop(user_id, None)

            for nb in affected:
                self._refresh_local_degree(nb)
            return True

    def list_edges(
        self,
        page: int = 1,
        page_size: int = 15,
        source: str = "",
        target: str = "",
        keyword: str = "",
    ) -> tuple[list[dict[str, Any]], int]:
        src_q = source.strip()
        dst_q = target.strip()
        kw = keyword.strip().lower()
        with self._lock:
            items: list[dict[str, Any]] = []
            for (s, t), e in self._edges.items():
                if src_q and s != src_q:
                    continue
                if dst_q and t != dst_q:
                    continue
                su = self._users.get(s, {})
                tu = self._users.get(t, {})
                s_nick = str(su.get("nickname") or s)
                t_nick = str(tu.get("nickname") or t)
                if kw:
                    hay = f"{s} {t} {s_nick} {t_nick} {e.get('relation_type', '')}".lower()
                    if kw not in hay:
                        continue
                items.append(
                    {
                        "id": f"{s}->{t}",
                        "source": s,
                        "source_nickname": s_nick,
                        "target": t,
                        "target_nickname": t_nick,
                        "relation_type": str(e.get("relation_type") or "FOLLOWS"),
                        "weight": round(float(e.get("weight", 1.0)), 4),
                        "created_at": str(e.get("created_at") or "2026-01-01"),
                        "is_highlighted": False,
                    }
                )
            items.sort(key=lambda x: (x["source"], x["target"]))
            total = len(items)
            start = max(0, (page - 1) * page_size)
            return items[start : start + page_size], total

    def upsert_edge(
        self,
        source: str,
        target: str,
        relation_type: str = "FOLLOWS",
        weight: float = 1.0,
        created_at: str = "2026-01-01",
    ) -> dict[str, Any]:
        src = source.strip()
        dst = target.strip()
        if not src or not dst:
            raise ValueError("起始用户与目标用户 ID 不能为空")
        if src == dst:
            raise ValueError("不支持创建指向自身的关注关系（自环边）")
        with self._lock:
            if src not in self._users:
                raise KeyError(f"起始用户 '{src}' 不存在")
            if dst not in self._users:
                raise KeyError(f"目标用户 '{dst}' 不存在")
            record = {
                "source": src,
                "target": dst,
                "relation_type": relation_type.strip().upper() or "FOLLOWS",
                "weight": round(float(weight), 4),
                "created_at": created_at or "2026-01-01",
            }
            self._edges[(src, dst)] = record
            self._out_adj.setdefault(src, set()).add(dst)
            self._in_adj.setdefault(dst, set()).add(src)
            self._refresh_local_degree(src)
            self._refresh_local_degree(dst)
            return {
                "id": f"{src}->{dst}",
                "source": src,
                "source_nickname": str(self._users[src].get("nickname") or src),
                "target": dst,
                "target_nickname": str(self._users[dst].get("nickname") or dst),
                "relation_type": record["relation_type"],
                "weight": record["weight"],
                "created_at": record["created_at"],
                "is_highlighted": False,
            }

    def delete_edge(self, source: str, target: str) -> bool:
        src = source.strip()
        dst = target.strip()
        with self._lock:
            if (src, dst) not in self._edges:
                return False
            self._edges.pop((src, dst), None)
            if src in self._out_adj:
                self._out_adj[src].discard(dst)
            if dst in self._in_adj:
                self._in_adj[dst].discard(src)
            self._refresh_local_degree(src)
            self._refresh_local_degree(dst)
            return True

    # ============================================================
    # 四类专项社交图查询
    # ============================================================
    def query_friends(
        self,
        user_id: str,
        direction: str = "all",
    ) -> Optional[dict[str, Any]]:
        t0 = time.perf_counter()
        with self._lock:
            center = self._users.get(user_id)
            if not center:
                return None
            total_n = len(self._users)
            total_e = len(self._edges)

            out_set = self._out_adj.get(user_id, set())
            in_set = self._in_adj.get(user_id, set())
            all_nbs = out_set | in_set

            friends: list[dict[str, Any]] = []
            selected_ids: list[str] = [user_id]

            for nb_id in all_nbs:
                if nb_id == user_id or nb_id not in self._users:
                    continue
                is_out = nb_id in out_set
                is_in = nb_id in in_set
                if is_out and is_in:
                    rel_dir = "mutual"
                elif is_out:
                    rel_dir = "outgoing"
                else:
                    rel_dir = "incoming"

                if direction == "mutual" and rel_dir != "mutual":
                    continue
                if direction == "outgoing" and not is_out:
                    continue
                if direction == "incoming" and not is_in:
                    continue

                nb_user = self._users[nb_id]
                friends.append(
                    {
                        "id": nb_id,
                        "nickname": str(nb_user.get("nickname") or nb_id),
                        "department": str(nb_user.get("department") or "未分组"),
                        "direction": rel_dir,
                        "degree": int(nb_user.get("degree", 0) or 0),
                    }
                )
                selected_ids.append(nb_id)

            friends.sort(key=lambda x: (-x["degree"], x["id"]))
            friend_order = [f["id"] for f in friends]

            nodes_out = [normalize_user_node(center, role="center", hop_distance=0)]
            for fid in friend_order:
                nodes_out.append(normalize_user_node(self._users[fid], role="neighbor", hop_distance=1))

            node_set = set(selected_ids)
            edges_out = [
                normalize_graph_edge(e, is_highlighted=(s == user_id or t == user_id))
                for (s, t), e in self._edges.items()
                if s in node_set and t in node_set
            ]

        elapsed = (time.perf_counter() - t0) * 1000.0
        graph = build_graph_data(
            nodes=nodes_out,
            edges=edges_out,
            query_time_ms=elapsed,
            total_nodes_in_db=total_n,
            total_edges_in_db=total_e,
            highlight_node_ids=[user_id],
            summary=f"用户 {center.get('nickname', user_id)} 共匹配到 {len(friends)} 位关联好友",
        )
        return {"graph": graph, "friends": friends}

    def query_common_friends(
        self,
        user_a: str,
        user_b: str,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        if user_a == user_b:
            raise ValueError("共同好友查询的两个用户不能相同")
        with self._lock:
            ua = self._users.get(user_a)
            if not ua:
                raise KeyError(f"用户 '{user_a}' 不存在")
            ub = self._users.get(user_b)
            if not ub:
                raise KeyError(f"用户 '{user_b}' 不存在")

            total_n = len(self._users)
            total_e = len(self._edges)

            nbs_a = (self._out_adj.get(user_a, set()) | self._in_adj.get(user_a, set())) - {user_a, user_b}
            nbs_b = (self._out_adj.get(user_b, set()) | self._in_adj.get(user_b, set())) - {user_a, user_b}
            common_ids = sorted(
                nbs_a & nbs_b,
                key=lambda cid: (-int(self._users[cid].get("degree", 0) or 0), cid),
            )

            common_friends = [
                {
                    "id": cid,
                    "nickname": str(self._users[cid].get("nickname") or cid),
                    "department": str(self._users[cid].get("department") or "未分组"),
                    "degree": int(self._users[cid].get("degree", 0) or 0),
                }
                for cid in common_ids
            ]

            nodes_out = [
                normalize_user_node(ua, role="start", hop_distance=0),
                normalize_user_node(ub, role="end", hop_distance=0),
            ]
            for cid in common_ids:
                nodes_out.append(normalize_user_node(self._users[cid], role="common_friend", hop_distance=1))

            common_set = set(common_ids)
            node_set = {user_a, user_b} | common_set
            edges_out = []
            for (s, t), e in self._edges.items():
                if s in node_set and t in node_set:
                    hl = (s in (user_a, user_b) and t in common_set) or (t in (user_a, user_b) and s in common_set)
                    edges_out.append(normalize_graph_edge(e, is_highlighted=hl))

        elapsed = (time.perf_counter() - t0) * 1000.0
        graph = build_graph_data(
            nodes=nodes_out,
            edges=edges_out,
            query_time_ms=elapsed,
            total_nodes_in_db=total_n,
            total_edges_in_db=total_e,
            highlight_node_ids=common_ids,
            summary=f"发现 {len(common_friends)} 位共同好友",
        )
        return {"graph": graph, "common_friends": common_friends}

    def query_shortest_path(
        self,
        user_a: str,
        user_b: str,
        max_hops: int = 8,
        directed: bool = False,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        safe_hops = max(1, min(int(max_hops), 15))
        with self._lock:
            ua = self._users.get(user_a)
            if not ua:
                raise KeyError(f"起始用户 '{user_a}' 不存在")
            ub = self._users.get(user_b)
            if not ub:
                raise KeyError(f"目标用户 '{user_b}' 不存在")

            total_n = len(self._users)
            total_e = len(self._edges)

            if user_a == user_b:
                elapsed = (time.perf_counter() - t0) * 1000.0
                node_a = normalize_user_node(ua, role="start", hop_distance=0)
                return {
                    "reachable": True,
                    "hop_length": 0,
                    "path_nodes": [{"id": user_a, "nickname": node_a["nickname"]}],
                    "graph": build_graph_data(
                        nodes=[node_a],
                        edges=[],
                        query_time_ms=elapsed,
                        total_nodes_in_db=total_n,
                        total_edges_in_db=total_e,
                        path_node_ids=[user_a],
                        highlight_node_ids=[user_a],
                        hop_length=0,
                        summary="起点与终点为同一用户，跳数为 0",
                    ),
                }

            # BFS 搜索最短路径（上限 safe_hops）
            parent: dict[str, Optional[str]] = {user_a: None}
            depth: dict[str, int] = {user_a: 0}
            queue: deque[str] = deque([user_a])
            found = False

            while queue:
                curr = queue.popleft()
                d = depth[curr]
                if d >= safe_hops:
                    continue
                if directed:
                    nbs = sorted(self._out_adj.get(curr, set()))
                else:
                    nbs = sorted(self._out_adj.get(curr, set()) | self._in_adj.get(curr, set()))

                for nxt in nbs:
                    if nxt not in parent:
                        parent[nxt] = curr
                        depth[nxt] = d + 1
                        if nxt == user_b:
                            found = True
                            break
                        queue.append(nxt)
                if found:
                    break

            if not found:
                elapsed = (time.perf_counter() - t0) * 1000.0
                nodes_out = [
                    normalize_user_node(ua, role="start", hop_distance=0),
                    normalize_user_node(ub, role="end", hop_distance=0),
                ]
                return {
                    "reachable": False,
                    "hop_length": None,
                    "path_nodes": [],
                    "graph": build_graph_data(
                        nodes=nodes_out,
                        edges=[],
                        query_time_ms=elapsed,
                        total_nodes_in_db=total_n,
                        total_edges_in_db=total_e,
                        path_node_ids=[],
                        highlight_node_ids=[],
                        hop_length=None,
                        summary=f"用户 {ua.get('nickname', user_a)} 与 {ub.get('nickname', user_b)} 在 {safe_hops} 跳内不可达",
                    ),
                }

            # 回溯构造路径
            path_ids: list[str] = []
            cur_opt: Optional[str] = user_b
            while cur_opt is not None:
                path_ids.append(cur_opt)
                cur_opt = parent[cur_opt]
            path_ids.reverse()
            hop_len = len(path_ids) - 1

            nodes_out = []
            path_nodes = []
            for idx, pid in enumerate(path_ids):
                pu = self._users[pid]
                if idx == 0:
                    role = "start"
                elif idx == hop_len:
                    role = "end"
                else:
                    role = "path_node"
                nodes_out.append(normalize_user_node(pu, role=role, hop_distance=idx))
                path_nodes.append({"id": pid, "nickname": str(pu.get("nickname") or pid)})

            edges_out = []
            seen_edges: set[tuple[str, str]] = set()
            for idx in range(hop_len):
                u_id, v_id = path_ids[idx], path_ids[idx + 1]
                if (u_id, v_id) in self._edges:
                    edges_out.append(normalize_graph_edge(self._edges[(u_id, v_id)], is_highlighted=True))
                    seen_edges.add((u_id, v_id))
                if not directed and (v_id, u_id) in self._edges and (v_id, u_id) not in seen_edges:
                    edges_out.append(normalize_graph_edge(self._edges[(v_id, u_id)], is_highlighted=True))
                    seen_edges.add((v_id, u_id))

        elapsed = (time.perf_counter() - t0) * 1000.0
        graph = build_graph_data(
            nodes=nodes_out,
            edges=edges_out,
            query_time_ms=elapsed,
            total_nodes_in_db=total_n,
            total_edges_in_db=total_e,
            path_node_ids=path_ids,
            highlight_node_ids=path_ids,
            hop_length=hop_len,
            summary=f"找到最短路径，共 {hop_len} 跳（途经 {len(path_ids)} 个节点）",
        )
        return {
            "reachable": True,
            "hop_length": hop_len,
            "path_nodes": path_nodes,
            "graph": graph,
        }

    def query_n_hop(
        self,
        user_id: str,
        hops: int = 2,
        limit: int = 250,
    ) -> Optional[dict[str, Any]]:
        t0 = time.perf_counter()
        safe_hops = max(1, min(int(hops), 4))
        with self._lock:
            center = self._users.get(user_id)
            if not center:
                return None

            total_n = len(self._users)
            total_e = len(self._edges)

            dist: dict[str, int] = {user_id: 0}
            queue: deque[str] = deque([user_id])
            while queue:
                curr = queue.popleft()
                d = dist[curr]
                if d >= safe_hops:
                    continue
                for nxt in self._out_adj.get(curr, set()) | self._in_adj.get(curr, set()):
                    if nxt not in dist and nxt in self._users:
                        dist[nxt] = d + 1
                        queue.append(nxt)

            hop_dist_counts = {str(h): 0 for h in range(1, safe_hops + 1)}
            other_ids = []
            for uid, d in dist.items():
                if d >= 1:
                    hop_dist_counts[str(d)] += 1
                    other_ids.append(uid)

            other_ids.sort(key=lambda uid: (dist[uid], -int(self._users[uid].get("degree", 0) or 0), uid))

            truncated = (len(other_ids) + 1) > limit
            selected_others = other_ids[: max(0, limit - 1)]
            selected_all = [user_id] + selected_others
            selected_set = set(selected_all)

            nodes_out = [normalize_user_node(center, role="center", hop_distance=0)]
            for uid in selected_others:
                nodes_out.append(normalize_user_node(self._users[uid], role="neighbor", hop_distance=dist[uid]))

            edges_out = [
                normalize_graph_edge(e, is_highlighted=(s == user_id or t == user_id))
                for (s, t), e in self._edges.items()
                if s in selected_set and t in selected_set
            ]

        elapsed = (time.perf_counter() - t0) * 1000.0
        graph = build_graph_data(
            nodes=nodes_out,
            edges=edges_out,
            query_time_ms=elapsed,
            total_nodes_in_db=total_n,
            total_edges_in_db=total_e,
            truncated=truncated,
            highlight_node_ids=[user_id],
            summary=f"{safe_hops} 跳邻域共发现 {len(other_ids)} 个邻居节点，当前返回 {len(nodes_out)} 个节点",
        )
        return {
            "graph": graph,
            "hop_distribution": hop_dist_counts,
        }
