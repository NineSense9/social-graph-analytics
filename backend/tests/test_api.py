from __future__ import annotations

import io
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.csv_utils import prepare_import_dataset
from app.engine.detector import run_anomaly_detection
from app.engine.features import extract_and_persist_features
from app.main import app
from app.storage.manager import get_graph_store
from app.storage.memory_store import MemoryGraphStore


@pytest.fixture(scope="session", autouse=True)
def restore_default_preset_after_suite():
    """整个测试套件执行完毕后，若存在 campus_social 预置数据集则自动恢复加载至图数据库，方便前后端联调开箱即用。"""
    yield
    preset_dir = get_settings().presets_dir / "campus_social"
    edges_path = preset_dir / "edges.csv"
    users_path = preset_dir / "users.csv"
    if edges_path.is_file():
        store = get_graph_store()
        users, edges = prepare_import_dataset(
            edges_path.read_bytes(),
            users_path.read_bytes() if users_path.is_file() else None,
        )
        store.bulk_import(users, edges, clear_existing=True)
        extract_and_persist_features(store)


@pytest.fixture()
def client() -> TestClient:
    with TestClient(app) as c:
        c.delete("/api/datasets/clear")
        yield c
        c.delete("/api/datasets/clear")


def _generate_synthetic_campus_csv(n_per_dept: int = 25, seed: int = 123) -> tuple[bytes, bytes]:
    """构造具有真实社群同质性、互关三角闭合与独立孤立节点的合成校园社交网络 CSV（不含异常）。"""
    rng = np.random.default_rng(seed)
    depts = ["计算机学院", "数学学院", "新媒体学院"]
    user_lines = ["id,username,nickname,department,bio,account_age_days,post_count,is_anomaly,anomaly_type"]
    edge_lines = ["source,target,relation_type,weight,created_at"]

    dept_nodes: dict[str, list[str]] = {d: [] for d in depts}
    idx = 1
    for d in depts:
        for _ in range(n_per_dept):
            uid = f"U{idx:04d}"
            idx += 1
            dept_nodes[d].append(uid)
            age = int(rng.integers(120, 900))
            posts = int(rng.integers(10, 120))
            user_lines.append(f"{uid},user_{idx},{d[:2]}同学{idx},{d},校园正常用户,{age},{posts},0,normal")

    # 添加两个与主连通分量完全隔离的节点用于测试不可达最短路径
    user_lines.append("U_ISO_1,iso_user_1,孤立节点甲,测试组,孤立无连接测试,100,5,0,normal")
    user_lines.append("U_ISO_2,iso_user_2,孤立节点乙,测试组,孤立无连接测试,100,5,0,normal")
    edge_lines.append("U_ISO_1,U_ISO_2,FOLLOWS,1.0,2026-01-15")

    edge_set: set[tuple[str, str]] = {("U_ISO_1", "U_ISO_2")}

    # 院系内部构造局部环形 + 三角闭合互关网络（使正常用户拥有较高互关率与 ~0.35 局部聚类系数）
    for d in depts:
        nodes = dept_nodes[d]
        m = len(nodes)
        for i in range(m):
            for offset in (1, 2, 3):
                nb = nodes[(i + offset) % m]
                u = nodes[i]
                edge_set.add((u, nb))
                if rng.random() < 0.78:
                    edge_set.add((nb, u))

    # 院系之间少量跨群桥接好友
    for i in range(len(depts)):
        d1 = dept_nodes[depts[i]]
        d2 = dept_nodes[depts[(i + 1) % len(depts)]]
        for k in range(4):
            u, v = d1[k], d2[k]
            edge_set.add((u, v))
            edge_set.add((v, u))

    for s, t in sorted(edge_set):
        if (s, t) != ("U_ISO_1", "U_ISO_2"):
            edge_lines.append(f"{s},{t},FOLLOWS,1.0,2026-02-01")

    return "\n".join(user_lines).encode("utf-8"), "\n".join(edge_lines).encode("utf-8")


def test_health_and_empty_stats(client: TestClient) -> None:
    res = client.get("/api/system/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["storage_mode"] in ("neo4j", "memory_fallback")
    assert isinstance(body["neo4j_connected"], bool)
    assert body["node_count"] == 0
    assert body["edge_count"] == 0
    assert body["anomaly_count"] == 0

    stats = client.get("/api/system/stats")
    assert stats.status_code == 200
    s_body = stats.json()
    assert s_body["node_count"] == 0
    assert s_body["avg_degree"] == 0.0
    assert s_body["density"] == 0.0
    assert s_body["anomaly_breakdown"] == {"normal": 0, "spammer": 0, "clique": 0, "random_bot": 0}


def test_presets_endpoint_and_missing_preset(client: TestClient) -> None:
    res = client.get("/api/datasets/presets")
    assert res.status_code == 200
    presets = res.json()["presets"]
    assert isinstance(presets, list)

    # 若仓库下已有预置数据集，顺带验证一键加载预置数据集
    if presets:
        first_id = presets[0]["id"]
        load_res = client.post("/api/datasets/load-preset", json={"preset_id": first_id, "clear_existing": True})
        assert load_res.status_code == 200
        l_body = load_res.json()
        assert l_body["preset_id"] == first_id
        assert l_body["imported_nodes"] > 0
        assert l_body["imported_edges"] > 0

    not_found = client.post(
        "/api/datasets/load-preset",
        json={"preset_id": "non_existent_preset_xyz", "clear_existing": True},
    )
    assert not_found.status_code == 404
    assert "detail" in not_found.json()


def test_import_csv_edges_only_and_full(client: TestClient) -> None:
    # 1) 仅上传 edges.csv 时自动提取并创建基础 User 节点
    edges_only = b"source,target,weight\nA01,A02,1.5\nA02,A03,1.0\nA03,A01,2.0\n"
    r1 = client.post(
        "/api/datasets/import-csv",
        files={"edges_file": ("edges.csv", io.BytesIO(edges_only), "text/csv")},
        data={"clear_existing": "true"},
    )
    assert r1.status_code == 200
    b1 = r1.json()
    assert b1["imported_nodes"] == 3
    assert b1["imported_edges"] == 3
    assert b1["anomaly_count"] == 0

    # 2) 上传完整 users.csv + edges.csv 并覆盖旧图
    users_csv, edges_csv = _generate_synthetic_campus_csv(n_per_dept=15)
    r2 = client.post(
        "/api/datasets/import-csv",
        files={
            "edges_file": ("edges.csv", io.BytesIO(edges_csv), "text/csv"),
            "users_file": ("users.csv", io.BytesIO(users_csv), "text/csv"),
        },
        data={"clear_existing": "true"},
    )
    assert r2.status_code == 200
    b2 = r2.json()
    assert b2["imported_nodes"] == 47  # 15 * 3 + 2 孤立测试节点

    sub = client.get("/api/graph/subgraph", params={"limit": 20, "department": "计算机学院"})
    assert sub.status_code == 200
    sub_body = sub.json()
    assert sub_body["meta"]["returned_nodes"] == 15
    assert all(n["department"] == "计算机学院" for n in sub_body["nodes"])
    assert any(n["degree"] > 0 for n in sub_body["nodes"])


def test_users_and_edges_crud(client: TestClient) -> None:
    # 创建两个新用户
    u1_resp = client.post(
        "/api/graph/users",
        json={
            "id": "U0901",
            "username": "lin_yu",
            "nickname": "林宇",
            "department": "计算机学院",
            "bio": "图数据库研究者",
            "account_age_days": 400,
            "post_count": 55,
            "is_anomaly": 0,
            "anomaly_type": "normal",
        },
    )
    assert u1_resp.status_code == 200
    assert u1_resp.json()["id"] == "U0901"

    # 重复创建应报 400
    dup_resp = client.post("/api/graph/users", json={"id": "U0901", "nickname": "重复"})
    assert dup_resp.status_code == 400
    assert "detail" in dup_resp.json()

    u2_resp = client.post(
        "/api/graph/users",
        json={"id": "U0902", "nickname": "陈晨", "department": "数学学院"},
    )
    assert u2_resp.status_code == 200

    # 修改用户属性
    upd_resp = client.put("/api/graph/users/U0901", json={"bio": "更新后的个人简介", "post_count": 99})
    assert upd_resp.status_code == 200
    assert upd_resp.json()["bio"] == "更新后的个人简介"
    assert upd_resp.json()["post_count"] == 99

    # 创建双向关注边
    e1 = client.post(
        "/api/graph/edges",
        json={"source": "U0901", "target": "U0902", "relation_type": "FOLLOWS", "weight": 1.5},
    )
    assert e1.status_code == 200
    assert e1.json()["id"] == "U0901->U0902"
    assert e1.json()["source_nickname"] == "林宇"
    assert e1.json()["target_nickname"] == "陈晨"

    e2 = client.post(
        "/api/graph/edges",
        json={"source": "U0902", "target": "U0901", "relation_type": "FOLLOWS", "weight": 1.0},
    )
    assert e2.status_code == 200

    # 自环边应报 400
    self_loop = client.post("/api/graph/edges", json={"source": "U0901", "target": "U0901"})
    assert self_loop.status_code == 400

    # 查询用户详情与互关统计
    detail = client.get("/api/graph/users/U0901")
    assert detail.status_code == 200
    d_body = detail.json()
    assert d_body["user"]["degree"] == 2
    assert d_body["mutual_count"] == 1
    assert d_body["following"][0]["is_mutual"] is True
    assert d_body["followers"][0]["is_mutual"] is True

    # 分页查询用户与关系
    u_list = client.get("/api/graph/users", params={"keyword": "林宇", "page": 1, "page_size": 10})
    assert u_list.status_code == 200
    assert u_list.json()["total"] == 1

    e_list = client.get("/api/graph/edges", params={"source": "U0901"})
    assert e_list.status_code == 200
    assert e_list.json()["total"] == 1

    # 删除单条关系
    del_edge = client.delete("/api/graph/edges", params={"source": "U0901", "target": "U0902"})
    assert del_edge.status_code == 200
    assert del_edge.json()["message"] == "关系已删除"

    # 级联删除用户
    del_user = client.delete("/api/graph/users/U0901")
    assert del_user.status_code == 200
    assert del_user.json()["deleted_id"] == "U0901"
    assert client.get("/api/graph/users/U0901").status_code == 404


def test_four_specialized_graph_queries(client: TestClient) -> None:
    users_csv, edges_csv = _generate_synthetic_campus_csv(n_per_dept=12)
    client.post(
        "/api/datasets/import-csv",
        files={
            "edges_file": ("edges.csv", io.BytesIO(edges_csv), "text/csv"),
            "users_file": ("users.csv", io.BytesIO(users_csv), "text/csv"),
        },
        data={"clear_existing": "true"},
    )

    # 1) 好友列表查询（all / outgoing / incoming / mutual）
    for direction in ("all", "outgoing", "incoming", "mutual"):
        f_res = client.get("/api/query/friends", params={"user_id": "U0001", "direction": direction})
        assert f_res.status_code == 200
        fb = f_res.json()
        assert "graph" in fb and "friends" in fb
        roles = {n["id"]: n["role"] for n in fb["graph"]["nodes"]}
        assert roles["U0001"] == "center"
        if direction == "mutual":
            assert all(item["direction"] == "mutual" for item in fb["friends"])

    # 2) 共同好友查询
    cf_res = client.get("/api/query/common-friends", params={"user_a": "U0001", "user_b": "U0003"})
    assert cf_res.status_code == 200
    cfb = cf_res.json()
    assert len(cfb["common_friends"]) >= 1
    cf_ids = {item["id"] for item in cfb["common_friends"]}
    assert "U0002" in cf_ids
    assert set(cfb["graph"]["meta"]["highlight_node_ids"]) == cf_ids

    # 相同用户查共同好友应返回 400
    same_cf = client.get("/api/query/common-friends", params={"user_a": "U0001", "user_b": "U0001"})
    assert same_cf.status_code == 400

    # 3) 最短路径查询（可达 + 跨连通分量不可达绝不报 500）
    sp_ok = client.get(
        "/api/query/shortest-path",
        params={"user_a": "U0001", "user_b": "U0020", "max_hops": 8, "directed": True},
    )
    assert sp_ok.status_code == 200
    sp_body = sp_ok.json()
    assert sp_body["reachable"] is True
    assert sp_body["hop_length"] >= 1
    assert sp_body["path_nodes"][0]["id"] == "U0001"
    assert sp_body["path_nodes"][-1]["id"] == "U0020"
    assert any(e["is_highlighted"] is True for e in sp_body["graph"]["edges"])

    sp_unreach = client.get(
        "/api/query/shortest-path",
        params={"user_a": "U0001", "user_b": "U_ISO_1", "max_hops": 6, "directed": False},
    )
    assert sp_unreach.status_code == 200
    un_body = sp_unreach.json()
    assert un_body["reachable"] is False
    assert un_body["hop_length"] is None
    assert un_body["path_nodes"] == []
    assert len(un_body["graph"]["nodes"]) == 2

    # 4) N 跳邻居查询
    nhop = client.get("/api/query/n-hop", params={"user_id": "U0001", "hops": 2, "limit": 20})
    assert nhop.status_code == 200
    nh_body = nhop.json()
    assert "1" in nh_body["hop_distribution"] and "2" in nh_body["hop_distribution"]
    assert nh_body["graph"]["meta"]["returned_nodes"] <= 20
    assert all(0 <= n["hop_distance"] <= 2 for n in nh_body["graph"]["nodes"])


def test_unlabeled_detection_and_injected_four_model_evaluation(client: TestClient) -> None:
    users_csv, edges_csv = _generate_synthetic_campus_csv(n_per_dept=30, seed=2026)
    client.post(
        "/api/datasets/import-csv",
        files={
            "edges_file": ("edges.csv", io.BytesIO(edges_csv), "text/csv"),
            "users_file": ("users.csv", io.BytesIO(users_csv), "text/csv"),
        },
        data={"clear_existing": "true"},
    )

    # 阶段 A: 无 Ground Truth 时调用四算法检测
    unlabeled_res = client.post(
        "/api/anomaly/detect",
        json={
            "methods": ["zscore", "lof", "isolation_forest", "embedding_if"],
            "contamination": 0.05,
            "primary_method": "isolation_forest",
            "top_k": 15,
            "write_back": True,
        },
    )
    assert unlabeled_res.status_code == 200
    ub = unlabeled_res.json()
    assert ub["has_ground_truth"] is False
    assert ub["ground_truth_anomalies"] == 0
    for mr in ub["method_results"]:
        assert mr["precision"] is None
        assert mr["recall"] is None
        assert mr["f1"] is None
        assert mr["auc"] is None
        assert mr["per_type_recall"] is None
    assert len(ub["rankings"]) == 15

    # 阶段 B: 在线注入三模式异常节点 (spammer + clique + random_bot)
    inj_res = client.post(
        "/api/anomaly/inject",
        json={
            "ratio": 0.10,
            "spammer_weight": 0.4,
            "clique_weight": 0.35,
            "random_bot_weight": 0.25,
            "seed": 42,
        },
    )
    assert inj_res.status_code == 200
    ib = inj_res.json()
    assert ib["injected_nodes"] >= 8
    assert ib["injected_edges"] > 20
    assert ib["breakdown"]["spammer"] >= 1
    assert ib["breakdown"]["clique"] >= 1
    assert ib["breakdown"]["random_bot"] >= 1

    # 阶段 C: 显式提取 6 维图结构特征并校验区分度
    feat_res = client.post("/api/anomaly/extract-features")
    assert feat_res.status_code == 200
    fb = feat_res.json()
    assert fb["feature_names"] == [
        "degree",
        "in_out_ratio",
        "clustering_coef",
        "pagerank",
        "avg_neighbor_degree",
        "reciprocity",
    ]
    assert fb["feature_averages"]["anomaly"]["degree"] > fb["feature_averages"]["normal"]["degree"]
    assert fb["feature_averages"]["anomaly"]["in_out_ratio"] > fb["feature_averages"]["normal"]["in_out_ratio"]

    # 阶段 D: 运行全部四类异常检测方法并验证评估指标与分类型召回率
    contamination = round(ib["total_anomalies"] / float(ib["total_nodes"]), 4)
    det_res = client.post(
        "/api/anomaly/detect",
        json={
            "methods": ["zscore", "lof", "isolation_forest", "embedding_if"],
            "contamination": contamination,
            "primary_method": "embedding_if",
            "top_k": 30,
            "write_back": True,
        },
    )
    assert det_res.status_code == 200
    db = det_res.json()
    assert db["has_ground_truth"] is True
    assert db["ground_truth_anomalies"] == ib["total_anomalies"]
    assert db["primary_method"] == "embedding_if"
    assert len(db["method_results"]) == 4

    by_method = {m["method"]: m for m in db["method_results"]}
    assert set(by_method.keys()) == {"zscore", "lof", "isolation_forest", "embedding_if"}

    for m_name, mr in by_method.items():
        assert mr["category"] in ("statistical", "machine_learning")
        assert 0.0 <= mr["precision"] <= 1.0
        assert 0.0 <= mr["recall"] <= 1.0
        assert 0.0 <= mr["f1"] <= 1.0
        assert 0.65 <= mr["auc"] <= 1.0, f"{m_name} AUC 偏低: {mr['auc']}"
        assert set(mr["per_type_recall"].keys()) == {"spammer", "clique", "random_bot"}
        assert mr["tp"] + mr["fp"] == mr["predicted_count"]
        assert mr["tp"] + mr["fn"] == ib["total_anomalies"]

    # 机器学习模型孤立森林与谱嵌入+孤立森林的 ROC-AUC 应表现优异
    assert by_method["isolation_forest"]["auc"] >= 0.85
    assert by_method["embedding_if"]["auc"] >= 0.85

    # 验证共识度矩阵与排行榜单调性
    assert len(db["overlap_summary"]["pairwise_jaccard"]) == 6
    scores_seq = [item["anomaly_score"] for item in db["rankings"]]
    assert scores_seq == sorted(scores_seq, reverse=True)
    assert all(0.0 <= s <= 1.0 for s in scores_seq)
    assert all(item["eval_tag"] in ("TP", "FP", "FN", "TN") for item in db["rankings"])
    assert all(
        set(item["method_scores"].keys()) == {"zscore", "lof", "isolation_forest", "embedding_if"}
        for item in db["rankings"]
    )

    # 验证 write_back 已将预测异常持久化回图存储层
    pred_users = client.get("/api/graph/users", params={"anomaly_filter": "pred_anomaly", "page_size": 100})
    assert pred_users.status_code == 200
    assert pred_users.json()["total"] == by_method["embedding_if"]["predicted_count"]


def test_memory_fallback_store_full_parity() -> None:
    """独立验证 MemoryGraphStore 在 Neo4j 离线场景下的完整 CRUD、四类图查询与四模型异常检测能力。"""
    mem = MemoryGraphStore()
    users_csv, edges_csv = _generate_synthetic_campus_csv(n_per_dept=15, seed=99)
    users, edges = prepare_import_dataset(edges_csv, users_csv)
    res = mem.bulk_import(users, edges, clear_existing=True)
    assert res["imported_nodes"] == 47

    created = mem.create_user({"id": "M_NEW", "nickname": "内存新用户", "department": "计算机学院"})
    assert created["id"] == "M_NEW"
    mem.upsert_edge("M_NEW", "U0001", "FOLLOWS", 1.0, "2026-03-01")
    assert mem.query_friends("M_NEW", "outgoing")["friends"][0]["id"] == "U0001"
    assert mem.query_shortest_path("M_NEW", "U_ISO_1", max_hops=6)["reachable"] is False
    assert mem.query_n_hop("U0001", hops=2, limit=25)["hop_distribution"]["1"] >= 1
    assert mem.delete_user("M_NEW") is True

    det = run_anomaly_detection(mem, ["zscore", "lof", "isolation_forest", "embedding_if"], contamination=0.06)
    assert det["total_nodes"] == 47
    assert len(det["method_results"]) == 4


def test_export_dataset_formats(client: TestClient) -> None:
    """验证 /api/datasets/export 支持 users_csv、edges_csv 与 json 三种导出格式。"""
    edges_only = b"source,target,weight\nE01,E02,1.0\nE02,E03,2.0\n"
    r_imp = client.post(
        "/api/datasets/import-csv",
        files={"edges_file": ("edges.csv", io.BytesIO(edges_only), "text/csv")},
        data={"clear_existing": "true"},
    )
    assert r_imp.status_code == 200

    r_u = client.get("/api/datasets/export", params={"format": "users_csv"})
    assert r_u.status_code == 200
    assert "text/csv" in r_u.headers["content-type"]
    assert "attachment;" in r_u.headers["content-disposition"]
    assert r_u.content.startswith(b"\xef\xbb\xbf")
    text_u = r_u.content.decode("utf-8-sig")
    assert "id,username,nickname" in text_u and "E01" in text_u

    r_e = client.get("/api/datasets/export", params={"format": "edges_csv"})
    assert r_e.status_code == 200
    text_e = r_e.content.decode("utf-8-sig")
    assert "source,target,relation_type,weight,created_at" in text_e and "E01,E02" in text_e

    r_j = client.get("/api/datasets/export", params={"format": "json"})
    assert r_j.status_code == 200
    j_body = r_j.json()
    assert j_body["node_count"] == 3
    assert j_body["edge_count"] == 2
    assert len(j_body["nodes"]) == 3
    assert len(j_body["edges"]) == 2

    r_pdf = client.get("/api/datasets/export", params={"format": "pdf", "dataset_name": "测试图谱"})
    assert r_pdf.status_code == 200
    assert "application/pdf" in r_pdf.headers["content-type"]
    assert r_pdf.content.startswith(b"%PDF-")
    assert len(r_pdf.content) > 2000


def test_pdf_reports_all_modules(client: TestClient) -> None:
    """验证异常检测报告、三类关系查询报告与个人社交圈体检档案 PDF 均能正确生成。"""
    users_csv, edges_csv = _generate_synthetic_campus_csv(n_per_dept=12, seed=77)
    client.post(
        "/api/datasets/import-csv",
        files={
            "edges_file": ("edges.csv", io.BytesIO(edges_csv), "text/csv"),
            "users_file": ("users.csv", io.BytesIO(users_csv), "text/csv"),
        },
        data={"clear_existing": "true"},
    )
    client.post("/api/anomaly/inject", json={"ratio": 0.12, "seed": 42})
    det_resp = client.post(
        "/api/anomaly/detect",
        json={
            "methods": ["zscore", "lof", "isolation_forest", "embedding_if"],
            "contamination": 0.12,
            "primary_method": "embedding_if",
            "top_k": 25,
            "write_back": True,
        },
    )
    assert det_resp.status_code == 200
    det_body = det_resp.json()

    # 1) 异常检测 PDF 报告
    r_anom = client.post(
        "/api/reports/anomaly-pdf",
        json={"dataset_name": "校园社交网络", "result": det_body},
    )
    assert r_anom.status_code == 200
    assert "application/pdf" in r_anom.headers["content-type"]
    assert r_anom.content.startswith(b"%PDF-")

    # 2) 最短路径 / 好友列表 / N 跳邻居 PDF 报告
    sp = client.get("/api/query/shortest-path", params={"user_a": "U0001", "user_b": "U0015", "max_hops": 6}).json()
    r_path = client.post(
        "/api/reports/query-pdf",
        json={
            "query_type": "path",
            "title": "U0001 到 U0015 最短路径报告",
            "dataset_name": "校园社交网络",
            "query_time_ms": sp["graph"]["meta"]["query_time_ms"],
            "cypher": "MATCH p = shortestPath((a:User)-[*..6]-(b:User)) RETURN p",
            "data": {
                "reachable": sp["reachable"],
                "hop_length": sp["hop_length"],
                "directed": False,
                "nodes": sp["graph"]["nodes"],
            },
        },
    )
    assert r_path.status_code == 200
    assert r_path.content.startswith(b"%PDF-")

    fr = client.get("/api/query/friends", params={"user_id": "U0001", "direction": "all"}).json()
    r_fr = client.post(
        "/api/reports/query-pdf",
        json={
            "query_type": "friends",
            "title": "U0001 的好友列表",
            "dataset_name": "校园社交网络",
            "query_time_ms": fr["graph"]["meta"]["query_time_ms"],
            "cypher": "MATCH (u:User {id: $uid})-[:FOLLOWS]-(f:User) RETURN f",
            "data": {"center_name": "计同1", "direction_label": "全部", "friends": fr["friends"]},
        },
    )
    assert r_fr.status_code == 200
    assert r_fr.content.startswith(b"%PDF-")

    nh = client.get("/api/query/n-hop", params={"user_id": "U0001", "hops": 2, "limit": 20}).json()
    r_nh = client.post(
        "/api/reports/query-pdf",
        json={
            "query_type": "nhop",
            "title": "U0001 的 2 跳扩散报告",
            "dataset_name": "校园社交网络",
            "query_time_ms": nh["graph"]["meta"]["query_time_ms"],
            "cypher": "MATCH p = (u:User)-[*1..2]-(n:User) RETURN n",
            "data": {
                "center_name": "计同1",
                "hops": 2,
                "reached": sum(nh["hop_distribution"].values()),
                "population": nh["graph"]["meta"]["total_nodes_in_db"] - 1,
                "hop_distribution": nh["hop_distribution"],
                "outer_people": nh["graph"]["nodes"][:10],
            },
        },
    )
    assert r_nh.status_code == 200
    assert r_nh.content.startswith(b"%PDF-")

    # 3) 个人社交圈体检档案 PDF
    r_user = client.get("/api/reports/user-pdf/U0001", params={"dataset_name": "校园社交网络"})
    assert r_user.status_code == 200
    assert "application/pdf" in r_user.headers["content-type"]
    assert r_user.content.startswith(b"%PDF-")

    assert client.get("/api/reports/user-pdf/NOT_EXIST_USER").status_code == 404



