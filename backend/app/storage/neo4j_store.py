from __future__ import annotations

import time
from collections import Counter
from typing import Any, Literal, Optional

from neo4j import Driver, GraphDatabase

from app.csv_utils import make_default_user_dict
from app.storage.base import (
    BaseGraphStore,
    build_graph_data,
    normalize_graph_edge,
    normalize_user_node,
)

BATCH_SIZE = 1000


class Neo4jGraphStore(BaseGraphStore):
    """基于 Neo4j 5 官方驱动与原生 Cypher 的主图数据库存储引擎。"""

    storage_mode: Literal["neo4j", "memory_fallback"] = "neo4j"

    def __init__(
        self,
        uri: str,
        user: str,
        password: str,
        database: str = "neo4j",
    ) -> None:
        self._uri = uri
        self._user = user
        self._password = password
        self._database = database
        self._driver: Driver = GraphDatabase.driver(
            uri,
            auth=(user, password),
            connection_timeout=2.0,
            max_transaction_retry_time=3.0,
        )
        self._driver.verify_connectivity()
        self._ensure_constraints()

    def close(self) -> None:
        try:
            self._driver.close()
        except Exception:
            pass

    def _session(self):
        return self._driver.session(database=self._database)

    def _ensure_constraints(self) -> None:
        cypher = "CREATE CONSTRAINT user_id_unique IF NOT EXISTS FOR (u:User) REQUIRE u.id IS UNIQUE"
        with self._session() as session:
            session.run(cypher).consume()

    def is_connected(self) -> bool:
        try:
            with self._session() as session:
                rec = session.run("RETURN 1 AS ok").single()
                return bool(rec and rec["ok"] == 1)
        except Exception:
            return False

    def _refresh_degrees_for_ids(self, session, user_ids: list[str]) -> None:
        if not user_ids:
            return
        cypher = """
        UNWIND $ids AS uid
        MATCH (u:User {id: uid})
        WITH u,
             COUNT { (u)-[:FOLLOWS]->(:User) } AS out_deg,
             COUNT { (:User)-[:FOLLOWS]->(u) } AS in_deg
        SET u.out_degree = out_deg,
            u.in_degree = in_deg,
            u.degree = in_deg + out_deg,
            u.in_out_ratio = toFloat(out_deg + 1.0) / toFloat(in_deg + 1.0)
        """
        session.run(cypher, ids=list(set(user_ids))).consume()

    def _refresh_all_degrees(self, session) -> None:
        cypher = """
        MATCH (u:User)
        WITH u,
             COUNT { (u)-[:FOLLOWS]->(:User) } AS out_deg,
             COUNT { (:User)-[:FOLLOWS]->(u) } AS in_deg
        SET u.out_degree = out_deg,
            u.in_degree = in_deg,
            u.degree = in_deg + out_deg,
            u.in_out_ratio = toFloat(out_deg + 1.0) / toFloat(in_deg + 1.0)
        """
        session.run(cypher).consume()

    def get_counts(self) -> dict[str, int]:
        with self._session() as session:
            node_rec = session.run(
                """
                MATCH (u:User)
                RETURN count(u) AS node_count,
                       sum(CASE WHEN COALESCE(u.is_anomaly, 0) = 1 THEN 1 ELSE 0 END) AS anomaly_count,
                       sum(CASE WHEN COALESCE(u.predicted_anomaly, 0) = 1 THEN 1 ELSE 0 END) AS pred_count
                """
            ).single()
            edge_rec = session.run("MATCH (:User)-[r:FOLLOWS]->(:User) RETURN count(r) AS edge_count").single()

            return {
                "node_count": int(node_rec["node_count"] or 0) if node_rec else 0,
                "edge_count": int(edge_rec["edge_count"] or 0) if edge_rec else 0,
                "anomaly_count": int(node_rec["anomaly_count"] or 0) if node_rec else 0,
                "predicted_anomaly_count": int(node_rec["pred_count"] or 0) if node_rec else 0,
            }

    def get_stats(self) -> dict[str, Any]:
        counts = self.get_counts()
        n = counts["node_count"]
        m = counts["edge_count"]
        dept_counter: Counter[str] = Counter()
        breakdown = {"normal": 0, "spammer": 0, "clique": 0, "random_bot": 0}

        with self._session() as session:
            rows = session.run(
                """
                MATCH (u:User)
                RETURN COALESCE(u.department, '未分组') AS dept,
                       COALESCE(u.is_anomaly, 0) AS is_anom,
                       COALESCE(u.anomaly_type, 'normal') AS atype,
                       count(u) AS cnt
                """
            )
            for r in rows:
                cnt = int(r["cnt"])
                dept_counter[str(r["dept"] or "未分组")] += cnt
                if int(r["is_anom"]) == 1:
                    atype = str(r["atype"] or "random_bot")
                    if atype in ("spammer", "clique", "random_bot"):
                        breakdown[atype] += cnt
                    else:
                        breakdown["random_bot"] += cnt
                else:
                    breakdown["normal"] += cnt

        avg_degree = round((2.0 * m) / n, 2) if n > 0 else 0.0
        density = round(m / (n * (n - 1)), 4) if n > 1 else 0.0
        departments = [
            {"name": name, "count": c}
            for name, c in sorted(dept_counter.items(), key=lambda x: (-x[1], x[0]))
        ]
        return {
            "node_count": n,
            "edge_count": m,
            "anomaly_count": counts["anomaly_count"],
            "predicted_anomaly_count": counts["predicted_anomaly_count"],
            "avg_degree": avg_degree,
            "density": density,
            "departments": departments,
            "anomaly_breakdown": breakdown,
        }

    def clear_all(self) -> None:
        with self._session() as session:
            session.run("MATCH (n) DETACH DELETE n").consume()

    def bulk_import(
        self,
        users: list[dict[str, Any]],
        edges: list[dict[str, Any]],
        clear_existing: bool = False,
    ) -> dict[str, int]:
        user_cypher = """
        UNWIND $batch AS row
        MERGE (u:User {id: row.id})
        SET u += row.props
        """
        edge_cypher = """
        UNWIND $batch AS row
        MERGE (a:User {id: row.source})
        ON CREATE SET a.username = row.source,
                      a.nickname = row.source,
                      a.department = '未分组',
                      a.bio = '',
                      a.account_age_days = 365,
                      a.post_count = 20,
                      a.is_anomaly = 0,
                      a.anomaly_type = 'normal',
                      a.degree = 0,
                      a.in_degree = 0,
                      a.out_degree = 0,
                      a.in_out_ratio = 1.0,
                      a.clustering_coef = 0.0,
                      a.pagerank = 0.0,
                      a.avg_neighbor_degree = 0.0,
                      a.reciprocity = 0.0,
                      a.anomaly_score = 0.0,
                      a.predicted_anomaly = 0
        MERGE (b:User {id: row.target})
        ON CREATE SET b.username = row.target,
                      b.nickname = row.target,
                      b.department = '未分组',
                      b.bio = '',
                      b.account_age_days = 365,
                      b.post_count = 20,
                      b.is_anomaly = 0,
                      b.anomaly_type = 'normal',
                      b.degree = 0,
                      b.in_degree = 0,
                      b.out_degree = 0,
                      b.in_out_ratio = 1.0,
                      b.clustering_coef = 0.0,
                      b.pagerank = 0.0,
                      b.avg_neighbor_degree = 0.0,
                      b.reciprocity = 0.0,
                      b.anomaly_score = 0.0,
                      b.predicted_anomaly = 0
        WITH a, b, row
        MERGE (a)-[r:FOLLOWS]->(b)
        SET r.relation_type = row.relation_type,
            r.weight = row.weight,
            r.created_at = row.created_at
        """

        with self._session() as session:
            if clear_existing:
                session.run("MATCH (n) DETACH DELETE n").consume()

            user_rows = []
            for u in users:
                uid = str(u["id"]).strip()
                if not uid:
                    continue
                base = make_default_user_dict(uid)
                base.update(u)
                user_rows.append({"id": uid, "props": base})

            for i in range(0, len(user_rows), BATCH_SIZE):
                session.run(user_cypher, batch=user_rows[i : i + BATCH_SIZE]).consume()

            edge_rows = []
            for e in edges:
                src = str(e["source"]).strip()
                dst = str(e["target"]).strip()
                if not src or not dst or src == dst:
                    continue
                edge_rows.append(
                    {
                        "source": src,
                        "target": dst,
                        "relation_type": str(e.get("relation_type") or "FOLLOWS"),
                        "weight": float(e.get("weight", 1.0) if e.get("weight") is not None else 1.0),
                        "created_at": str(e.get("created_at") or "2026-01-01"),
                    }
                )

            for i in range(0, len(edge_rows), BATCH_SIZE):
                session.run(edge_cypher, batch=edge_rows[i : i + BATCH_SIZE]).consume()

            self._refresh_all_degrees(session)

        counts = self.get_counts()
        return {
            "imported_nodes": counts["node_count"],
            "imported_edges": counts["edge_count"],
            "anomaly_count": counts["anomaly_count"],
        }

    def export_all(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        with self._session() as session:
            u_rows = session.run("MATCH (u:User) RETURN properties(u) AS props")
            users = [dict(r["props"]) for r in u_rows]
            e_rows = session.run(
                """
                MATCH (a:User)-[r:FOLLOWS]->(b:User)
                RETURN a.id AS source,
                       b.id AS target,
                       COALESCE(r.relation_type, 'FOLLOWS') AS relation_type,
                       COALESCE(r.weight, 1.0) AS weight,
                       COALESCE(r.created_at, '2026-01-01') AS created_at
                """
            )
            edges = [dict(r) for r in e_rows]
            return users, edges

    def batch_update_user_features(self, updates: list[dict[str, Any]]) -> None:
        cypher = """
        UNWIND $batch AS row
        MATCH (u:User {id: row.id})
        SET u.degree = row.degree,
            u.in_degree = row.in_degree,
            u.out_degree = row.out_degree,
            u.in_out_ratio = row.in_out_ratio,
            u.clustering_coef = row.clustering_coef,
            u.pagerank = row.pagerank,
            u.avg_neighbor_degree = row.avg_neighbor_degree,
            u.reciprocity = row.reciprocity
        """
        with self._session() as session:
            for i in range(0, len(updates), BATCH_SIZE):
                session.run(cypher, batch=updates[i : i + BATCH_SIZE]).consume()

    def batch_update_predictions(self, updates: list[dict[str, Any]]) -> None:
        cypher = """
        UNWIND $batch AS row
        MATCH (u:User {id: row.id})
        SET u.anomaly_score = row.anomaly_score,
            u.predicted_anomaly = row.predicted_anomaly
        """
        with self._session() as session:
            for i in range(0, len(updates), BATCH_SIZE):
                session.run(cypher, batch=updates[i : i + BATCH_SIZE]).consume()

    def _fetch_induced_edges(
        self,
        session,
        node_ids: list[str],
        highlight_center: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        if not node_ids:
            return []
        rows = session.run(
            """
            MATCH (a:User)-[r:FOLLOWS]->(b:User)
            WHERE a.id IN $ids AND b.id IN $ids
            RETURN a.id AS source,
                   b.id AS target,
                   COALESCE(r.relation_type, 'FOLLOWS') AS relation_type,
                   COALESCE(r.weight, 1.0) AS weight,
                   COALESCE(r.created_at, '2026-01-01') AS created_at
            """,
            ids=node_ids,
        )
        edges = []
        for r in rows:
            hl = bool(highlight_center and (r["source"] == highlight_center or r["target"] == highlight_center))
            edges.append(normalize_graph_edge(dict(r), is_highlighted=hl))
        return edges

    def get_subgraph(
        self,
        limit: int = 250,
        department: str = "",
        prioritize_anomalies: bool = True,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        dept = department.strip()
        counts = self.get_counts()
        total_n = counts["node_count"]
        total_e = counts["edge_count"]

        with self._session() as session:
            cnt_rec = session.run(
                """
                MATCH (u:User)
                WHERE $dept = '' OR COALESCE(u.department, '未分组') = $dept
                RETURN count(u) AS cnt
                """,
                dept=dept,
            ).single()
            cand_count = int(cnt_rec["cnt"] or 0) if cnt_rec else 0
            truncated = cand_count > limit

            if prioritize_anomalies:
                order_clause = """
                ORDER BY CASE WHEN COALESCE(u.is_anomaly, 0) = 1 OR COALESCE(u.predicted_anomaly, 0) = 1 THEN 1 ELSE 0 END DESC,
                         COALESCE(u.anomaly_score, 0.0) DESC,
                         COALESCE(u.degree, 0) DESC,
                         u.id ASC
                """
            else:
                order_clause = "ORDER BY COALESCE(u.degree, 0) DESC, u.id ASC"

            u_rows = session.run(
                f"""
                MATCH (u:User)
                WHERE $dept = '' OR COALESCE(u.department, '未分组') = $dept
                RETURN properties(u) AS props
                {order_clause}
                LIMIT $limit
                """,
                dept=dept,
                limit=int(limit),
            )
            nodes_out = [normalize_user_node(dict(r["props"])) for r in u_rows]
            node_ids = [n["id"] for n in nodes_out]
            edges_out = self._fetch_induced_edges(session, node_ids)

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
        skip = max(0, (page - 1) * page_size)

        where_cypher = """
        WHERE ($dept = '' OR COALESCE(u.department, '未分组') = $dept)
          AND (
               $af = 'all'
               OR ($af = 'gt_anomaly' AND COALESCE(u.is_anomaly, 0) = 1)
               OR ($af = 'pred_anomaly' AND COALESCE(u.predicted_anomaly, 0) = 1)
               OR ($af = 'normal' AND COALESCE(u.is_anomaly, 0) = 0)
          )
          AND (
               $kw = ''
               OR toLower(u.id) CONTAINS $kw
               OR toLower(COALESCE(u.username, '')) CONTAINS $kw
               OR toLower(COALESCE(u.nickname, '')) CONTAINS $kw
               OR toLower(COALESCE(u.bio, '')) CONTAINS $kw
          )
        """
        params = {"dept": dept, "af": anomaly_filter, "kw": kw, "skip": skip, "limit": int(page_size)}
        with self._session() as session:
            total_rec = session.run(f"MATCH (u:User) {where_cypher} RETURN count(u) AS total", **params).single()
            total = int(total_rec["total"] or 0) if total_rec else 0
            rows = session.run(
                f"""
                MATCH (u:User)
                {where_cypher}
                RETURN properties(u) AS props
                ORDER BY COALESCE(u.is_anomaly, 0) DESC,
                         COALESCE(u.anomaly_score, 0.0) DESC,
                         COALESCE(u.degree, 0) DESC,
                         u.id ASC
                SKIP $skip LIMIT $limit
                """,
                **params,
            )
            items = [normalize_user_node(dict(r["props"])) for r in rows]
            return items, total

    def get_user(self, user_id: str) -> Optional[dict[str, Any]]:
        with self._session() as session:
            rec = session.run("MATCH (u:User {id: $uid}) RETURN properties(u) AS props", uid=user_id).single()
            return normalize_user_node(dict(rec["props"])) if rec else None

    def get_user_detail(self, user_id: str) -> Optional[dict[str, Any]]:
        with self._session() as session:
            rec = session.run("MATCH (u:User {id: $uid}) RETURN properties(u) AS props", uid=user_id).single()
            if not rec:
                return None
            user_obj = normalize_user_node(dict(rec["props"]))

            out_rows = session.run(
                """
                MATCH (u:User {id: $uid})-[:FOLLOWS]->(t:User)
                RETURN t.id AS id,
                       COALESCE(t.nickname, t.id) AS nickname,
                       COALESCE(t.department, '未分组') AS department,
                       EXISTS { MATCH (t)-[:FOLLOWS]->(u) } AS is_mutual
                ORDER BY t.id ASC
                """,
                uid=user_id,
            )
            following = [
                {
                    "id": str(r["id"]),
                    "nickname": str(r["nickname"]),
                    "department": str(r["department"]),
                    "is_mutual": bool(r["is_mutual"]),
                }
                for r in out_rows
            ]

            in_rows = session.run(
                """
                MATCH (s:User)-[:FOLLOWS]->(u:User {id: $uid})
                RETURN s.id AS id,
                       COALESCE(s.nickname, s.id) AS nickname,
                       COALESCE(s.department, '未分组') AS department,
                       EXISTS { MATCH (u)-[:FOLLOWS]->(s) } AS is_mutual
                ORDER BY s.id ASC
                """,
                uid=user_id,
            )
            followers = [
                {
                    "id": str(r["id"]),
                    "nickname": str(r["nickname"]),
                    "department": str(r["department"]),
                    "is_mutual": bool(r["is_mutual"]),
                }
                for r in in_rows
            ]

            mutual_count = sum(1 for item in following if item["is_mutual"])
            return {
                "user": user_obj,
                "following": following,
                "followers": followers,
                "mutual_count": mutual_count,
            }

    def create_user(self, user_data: dict[str, Any]) -> dict[str, Any]:
        uid = str(user_data["id"]).strip()
        if not uid:
            raise ValueError("用户 ID 不能为空")
        with self._session() as session:
            exists = session.run("MATCH (u:User {id: $uid}) RETURN u.id AS id", uid=uid).single()
            if exists:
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

            rec = session.run(
                """
                CREATE (u:User)
                SET u = $props
                RETURN properties(u) AS props
                """,
                props=node,
            ).single()
            return normalize_user_node(dict(rec["props"]))

    def update_user(self, user_id: str, updates: dict[str, Any]) -> Optional[dict[str, Any]]:
        with self._session() as session:
            rec = session.run("MATCH (u:User {id: $uid}) RETURN properties(u) AS props", uid=user_id).single()
            if not rec:
                return None
            current = dict(rec["props"])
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
            patch: dict[str, Any] = {}
            for k in allowed:
                if k in updates and updates[k] is not None:
                    patch[k] = updates[k]

            new_is_anom = int(patch.get("is_anomaly", current.get("is_anomaly", 0)) or 0)
            new_atype = str(patch.get("anomaly_type", current.get("anomaly_type", "normal")))
            if new_is_anom == 0:
                patch["anomaly_type"] = "normal"
            elif new_atype == "normal":
                patch["anomaly_type"] = "random_bot"

            updated = session.run(
                """
                MATCH (u:User {id: $uid})
                SET u += $patch
                RETURN properties(u) AS props
                """,
                uid=user_id,
                patch=patch,
            ).single()
            return normalize_user_node(dict(updated["props"]))

    def delete_user(self, user_id: str) -> bool:
        with self._session() as session:
            rec = session.run("MATCH (u:User {id: $uid}) RETURN u.id AS id", uid=user_id).single()
            if not rec:
                return False
            nb_rows = session.run(
                "MATCH (u:User {id: $uid})-[:FOLLOWS]-(nb:User) RETURN DISTINCT nb.id AS id",
                uid=user_id,
            )
            affected = [str(r["id"]) for r in nb_rows]
            session.run("MATCH (u:User {id: $uid}) DETACH DELETE u", uid=user_id).consume()
            self._refresh_degrees_for_ids(session, affected)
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
        skip = max(0, (page - 1) * page_size)

        where_cypher = """
        WHERE ($src = '' OR a.id = $src)
          AND ($dst = '' OR b.id = $dst)
          AND (
               $kw = ''
               OR toLower(a.id) CONTAINS $kw
               OR toLower(b.id) CONTAINS $kw
               OR toLower(COALESCE(a.nickname, '')) CONTAINS $kw
               OR toLower(COALESCE(b.nickname, '')) CONTAINS $kw
               OR toLower(COALESCE(r.relation_type, 'FOLLOWS')) CONTAINS $kw
          )
        """
        params = {"src": src_q, "dst": dst_q, "kw": kw, "skip": skip, "limit": int(page_size)}
        with self._session() as session:
            total_rec = session.run(
                f"MATCH (a:User)-[r:FOLLOWS]->(b:User) {where_cypher} RETURN count(r) AS total",
                **params,
            ).single()
            total = int(total_rec["total"] or 0) if total_rec else 0

            rows = session.run(
                f"""
                MATCH (a:User)-[r:FOLLOWS]->(b:User)
                {where_cypher}
                RETURN a.id AS source,
                       COALESCE(a.nickname, a.id) AS source_nickname,
                       b.id AS target,
                       COALESCE(b.nickname, b.id) AS target_nickname,
                       COALESCE(r.relation_type, 'FOLLOWS') AS relation_type,
                       COALESCE(r.weight, 1.0) AS weight,
                       COALESCE(r.created_at, '2026-01-01') AS created_at
                ORDER BY a.id ASC, b.id ASC
                SKIP $skip LIMIT $limit
                """,
                **params,
            )
            items = [
                {
                    "id": f"{r['source']}->{r['target']}",
                    "source": str(r["source"]),
                    "source_nickname": str(r["source_nickname"]),
                    "target": str(r["target"]),
                    "target_nickname": str(r["target_nickname"]),
                    "relation_type": str(r["relation_type"]),
                    "weight": round(float(r["weight"]), 4),
                    "created_at": str(r["created_at"]),
                    "is_highlighted": False,
                }
                for r in rows
            ]
            return items, total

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

        rel = relation_type.strip().upper() or "FOLLOWS"
        w = round(float(weight), 4)
        c_at = created_at or "2026-01-01"

        with self._session() as session:
            a_rec = session.run("MATCH (a:User {id: $id}) RETURN COALESCE(a.nickname, a.id) AS nick", id=src).single()
            if not a_rec:
                raise KeyError(f"起始用户 '{src}' 不存在")
            b_rec = session.run("MATCH (b:User {id: $id}) RETURN COALESCE(b.nickname, b.id) AS nick", id=dst).single()
            if not b_rec:
                raise KeyError(f"目标用户 '{dst}' 不存在")

            session.run(
                """
                MATCH (a:User {id: $src}), (b:User {id: $dst})
                MERGE (a)-[r:FOLLOWS]->(b)
                SET r.relation_type = $rel,
                    r.weight = $weight,
                    r.created_at = $created_at
                """,
                src=src,
                dst=dst,
                rel=rel,
                weight=w,
                created_at=c_at,
            ).consume()
            self._refresh_degrees_for_ids(session, [src, dst])

            return {
                "id": f"{src}->{dst}",
                "source": src,
                "source_nickname": str(a_rec["nick"]),
                "target": dst,
                "target_nickname": str(b_rec["nick"]),
                "relation_type": rel,
                "weight": w,
                "created_at": c_at,
                "is_highlighted": False,
            }

    def delete_edge(self, source: str, target: str) -> bool:
        src = source.strip()
        dst = target.strip()
        with self._session() as session:
            rec = session.run(
                """
                MATCH (a:User {id: $src})-[r:FOLLOWS]->(b:User {id: $dst})
                DELETE r
                RETURN count(r) AS deleted_cnt
                """,
                src=src,
                dst=dst,
            ).single()
            deleted = bool(rec and int(rec["deleted_cnt"] or 0) > 0)
            if deleted:
                self._refresh_degrees_for_ids(session, [src, dst])
            return deleted

    # ============================================================
    # 四类专项社交图查询（规范 Neo4j 5 Cypher）
    # ============================================================
    def query_friends(
        self,
        user_id: str,
        direction: str = "all",
    ) -> Optional[dict[str, Any]]:
        t0 = time.perf_counter()
        counts = self.get_counts()
        total_n, total_e = counts["node_count"], counts["edge_count"]

        with self._session() as session:
            c_rec = session.run("MATCH (u:User {id: $uid}) RETURN properties(u) AS props", uid=user_id).single()
            if not c_rec:
                return None
            center_props = dict(c_rec["props"])

            rows = session.run(
                """
                MATCH (center:User {id: $uid})-[:FOLLOWS]-(nb:User)
                WHERE nb.id <> center.id
                WITH DISTINCT center, nb
                WITH nb,
                     EXISTS { MATCH (center)-[:FOLLOWS]->(nb) } AS is_out,
                     EXISTS { MATCH (nb)-[:FOLLOWS]->(center) } AS is_in
                WITH nb, is_out, is_in,
                     CASE
                       WHEN is_out AND is_in THEN 'mutual'
                       WHEN is_out THEN 'outgoing'
                       ELSE 'incoming'
                     END AS rel_dir
                WHERE ($direction = 'all')
                   OR ($direction = 'mutual' AND rel_dir = 'mutual')
                   OR ($direction = 'outgoing' AND is_out)
                   OR ($direction = 'incoming' AND is_in)
                RETURN properties(nb) AS nb_props, rel_dir
                ORDER BY COALESCE(nb.degree, 0) DESC, nb.id ASC
                """,
                uid=user_id,
                direction=direction,
            )

            friends: list[dict[str, Any]] = []
            nodes_out = [normalize_user_node(center_props, role="center", hop_distance=0)]
            node_ids = [user_id]

            for r in rows:
                nb_p = dict(r["nb_props"])
                nb_node = normalize_user_node(nb_p, role="neighbor", hop_distance=1)
                nodes_out.append(nb_node)
                node_ids.append(nb_node["id"])
                friends.append(
                    {
                        "id": nb_node["id"],
                        "nickname": nb_node["nickname"],
                        "department": nb_node["department"],
                        "direction": str(r["rel_dir"]),
                        "degree": nb_node["degree"],
                    }
                )

            edges_out = self._fetch_induced_edges(session, node_ids, highlight_center=user_id)

        elapsed = (time.perf_counter() - t0) * 1000.0
        graph = build_graph_data(
            nodes=nodes_out,
            edges=edges_out,
            query_time_ms=elapsed,
            total_nodes_in_db=total_n,
            total_edges_in_db=total_e,
            highlight_node_ids=[user_id],
            summary=f"用户 {center_props.get('nickname', user_id)} 共匹配到 {len(friends)} 位关联好友",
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

        counts = self.get_counts()
        total_n, total_e = counts["node_count"], counts["edge_count"]

        with self._session() as session:
            ra = session.run("MATCH (u:User {id: $uid}) RETURN properties(u) AS props", uid=user_a).single()
            if not ra:
                raise KeyError(f"用户 '{user_a}' 不存在")
            rb = session.run("MATCH (u:User {id: $uid}) RETURN properties(u) AS props", uid=user_b).single()
            if not rb:
                raise KeyError(f"用户 '{user_b}' 不存在")

            ua_props = dict(ra["props"])
            ub_props = dict(rb["props"])

            rows = session.run(
                """
                MATCH (a:User {id: $user_a})--(c:User)--(b:User {id: $user_b})
                WHERE a.id <> b.id AND c.id <> a.id AND c.id <> b.id
                WITH DISTINCT c
                RETURN properties(c) AS c_props
                ORDER BY COALESCE(c.degree, 0) DESC, c.id ASC
                """,
                user_a=user_a,
                user_b=user_b,
            )

            nodes_out = [
                normalize_user_node(ua_props, role="start", hop_distance=0),
                normalize_user_node(ub_props, role="end", hop_distance=0),
            ]
            common_friends: list[dict[str, Any]] = []
            common_ids: list[str] = []

            for r in rows:
                cp = dict(r["c_props"])
                cn = normalize_user_node(cp, role="common_friend", hop_distance=1)
                nodes_out.append(cn)
                common_ids.append(cn["id"])
                common_friends.append(
                    {
                        "id": cn["id"],
                        "nickname": cn["nickname"],
                        "department": cn["department"],
                        "degree": cn["degree"],
                    }
                )

            all_ids = [user_a, user_b] + common_ids
            common_set = set(common_ids)
            raw_edges = self._fetch_induced_edges(session, all_ids)
            edges_out = []
            for e in raw_edges:
                s, t = e["source"], e["target"]
                e["is_highlighted"] = (s in (user_a, user_b) and t in common_set) or (
                    t in (user_a, user_b) and s in common_set
                )
                edges_out.append(e)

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
        counts = self.get_counts()
        total_n, total_e = counts["node_count"], counts["edge_count"]

        with self._session() as session:
            ra = session.run("MATCH (u:User {id: $uid}) RETURN properties(u) AS props", uid=user_a).single()
            if not ra:
                raise KeyError(f"起始用户 '{user_a}' 不存在")
            rb = session.run("MATCH (u:User {id: $uid}) RETURN properties(u) AS props", uid=user_b).single()
            if not rb:
                raise KeyError(f"目标用户 '{user_b}' 不存在")

            ua_props = dict(ra["props"])
            ub_props = dict(rb["props"])

            if user_a == user_b:
                elapsed = (time.perf_counter() - t0) * 1000.0
                node_a = normalize_user_node(ua_props, role="start", hop_distance=0)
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

            rel_pattern = f"-[:FOLLOWS*..{safe_hops}]->" if directed else f"-[:FOLLOWS*..{safe_hops}]-"
            rec = session.run(
                f"""
                MATCH (a:User {{id: $user_a}}), (b:User {{id: $user_b}})
                OPTIONAL MATCH p = shortestPath((a){rel_pattern}(b))
                RETURN CASE WHEN p IS NULL THEN [] ELSE [n IN nodes(p) | properties(n)] END AS p_nodes
                """,
                user_a=user_a,
                user_b=user_b,
            ).single()

            p_nodes_raw = list(rec["p_nodes"]) if rec and rec["p_nodes"] else []
            if not p_nodes_raw:
                elapsed = (time.perf_counter() - t0) * 1000.0
                return {
                    "reachable": False,
                    "hop_length": None,
                    "path_nodes": [],
                    "graph": build_graph_data(
                        nodes=[
                            normalize_user_node(ua_props, role="start", hop_distance=0),
                            normalize_user_node(ub_props, role="end", hop_distance=0),
                        ],
                        edges=[],
                        query_time_ms=elapsed,
                        total_nodes_in_db=total_n,
                        total_edges_in_db=total_e,
                        path_node_ids=[],
                        highlight_node_ids=[],
                        hop_length=None,
                        summary=f"用户 {ua_props.get('nickname', user_a)} 与 {ub_props.get('nickname', user_b)} 在 {safe_hops} 跳内不可达",
                    ),
                }

            hop_len = len(p_nodes_raw) - 1
            nodes_out = []
            path_nodes = []
            path_ids = []

            for idx, np_raw in enumerate(p_nodes_raw):
                np_dict = dict(np_raw)
                role = "start" if idx == 0 else ("end" if idx == hop_len else "path_node")
                norm_n = normalize_user_node(np_dict, role=role, hop_distance=idx)
                nodes_out.append(norm_n)
                path_ids.append(norm_n["id"])
                path_nodes.append({"id": norm_n["id"], "nickname": norm_n["nickname"]})

            pairs = [{"u": path_ids[i], "v": path_ids[i + 1]} for i in range(hop_len)]
            if directed:
                edge_query = """
                UNWIND $pairs AS pair
                MATCH (a:User {id: pair.u})-[r:FOLLOWS]->(b:User {id: pair.v})
                RETURN a.id AS source,
                       b.id AS target,
                       COALESCE(r.relation_type, 'FOLLOWS') AS relation_type,
                       COALESCE(r.weight, 1.0) AS weight,
                       COALESCE(r.created_at, '2026-01-01') AS created_at
                """
            else:
                edge_query = """
                UNWIND $pairs AS pair
                MATCH (a:User)-[r:FOLLOWS]->(b:User)
                WHERE (a.id = pair.u AND b.id = pair.v) OR (a.id = pair.v AND b.id = pair.u)
                RETURN DISTINCT a.id AS source,
                                b.id AS target,
                                COALESCE(r.relation_type, 'FOLLOWS') AS relation_type,
                                COALESCE(r.weight, 1.0) AS weight,
                                COALESCE(r.created_at, '2026-01-01') AS created_at
                """
            e_rows = session.run(edge_query, pairs=pairs)
            edges_out = [normalize_graph_edge(dict(er), is_highlighted=True) for er in e_rows]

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
        counts = self.get_counts()
        total_n, total_e = counts["node_count"], counts["edge_count"]

        with self._session() as session:
            c_rec = session.run("MATCH (u:User {id: $uid}) RETURN properties(u) AS props", uid=user_id).single()
            if not c_rec:
                return None
            center_props = dict(c_rec["props"])

            rows = session.run(
                f"""
                MATCH (center:User {{id: $uid}}), (nb:User)
                WHERE nb.id <> center.id
                MATCH p = shortestPath((center)-[:FOLLOWS*..{safe_hops}]-(nb))
                WITH nb, length(p) AS hop_distance
                RETURN properties(nb) AS nb_props, hop_distance
                ORDER BY hop_distance ASC, COALESCE(nb.degree, 0) DESC, nb.id ASC
                """,
                uid=user_id,
            )

            hop_dist_counts = {str(h): 0 for h in range(1, safe_hops + 1)}
            all_neighbors: list[tuple[dict[str, Any], int]] = []
            for r in rows:
                d = int(r["hop_distance"])
                if 1 <= d <= safe_hops:
                    hop_dist_counts[str(d)] += 1
                    all_neighbors.append((dict(r["nb_props"]), d))

            truncated = (len(all_neighbors) + 1) > limit
            selected_nbs = all_neighbors[: max(0, limit - 1)]

            nodes_out = [normalize_user_node(center_props, role="center", hop_distance=0)]
            node_ids = [user_id]
            for nb_p, d in selected_nbs:
                norm_n = normalize_user_node(nb_p, role="neighbor", hop_distance=d)
                nodes_out.append(norm_n)
                node_ids.append(norm_n["id"])

            edges_out = self._fetch_induced_edges(session, node_ids, highlight_center=user_id)

        elapsed = (time.perf_counter() - t0) * 1000.0
        graph = build_graph_data(
            nodes=nodes_out,
            edges=edges_out,
            query_time_ms=elapsed,
            total_nodes_in_db=total_n,
            total_edges_in_db=total_e,
            truncated=truncated,
            highlight_node_ids=[user_id],
            summary=f"{safe_hops} 跳邻域共发现 {len(all_neighbors)} 个邻居节点，当前返回 {len(nodes_out)} 个节点",
        )
        return {
            "graph": graph,
            "hop_distribution": hop_dist_counts,
        }
