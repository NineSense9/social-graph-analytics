from __future__ import annotations

import io
from datetime import date
from typing import Any, Optional
import pandas as pd


def _decode_csv_bytes(raw: bytes) -> str:
    """兼容 UTF-8 / UTF-8-BOM / GB18030 (Windows Excel) 的 CSV 字节解码。"""
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValueError("CSV 文件编码无法识别，请使用 UTF-8 或 GBK 编码保存")


def _clean_str(val: Any, default: str = "") -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return default
    s = str(val).strip()
    if not s or s.lower() == "nan":
        return default
    return s


def _clean_int(val: Any, default: int = 0) -> int:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return default
    try:
        return int(float(str(val).strip()))
    except (ValueError, TypeError):
        return default


def _clean_float(val: Any, default: float = 0.0) -> float:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return default
    try:
        return float(str(val).strip())
    except (ValueError, TypeError):
        return default


def make_default_user_dict(user_id: str) -> dict[str, Any]:
    """构造带完整默认字段的标准 User 字典。"""
    uid = str(user_id).strip()
    return {
        "id": uid,
        "username": uid,
        "nickname": uid,
        "department": "未分组",
        "bio": "",
        "account_age_days": 365,
        "post_count": 20,
        "is_anomaly": 0,
        "anomaly_type": "normal",
        "degree": 0,
        "in_degree": 0,
        "out_degree": 0,
        "in_out_ratio": 0.0,
        "clustering_coef": 0.0,
        "pagerank": 0.0,
        "avg_neighbor_degree": 0.0,
        "reciprocity": 0.0,
        "anomaly_score": 0.0,
        "predicted_anomaly": 0,
    }


def parse_edges_csv(raw_bytes: bytes) -> list[dict[str, Any]]:
    """解析并标准化 edges.csv。"""
    text = _decode_csv_bytes(raw_bytes)
    if not text.strip():
        raise ValueError("edges.csv 文件内容为空")
    try:
        df = pd.read_csv(io.StringIO(text), dtype=str)
    except Exception as exc:
        raise ValueError(f"edges.csv 解析失败：{exc}") from exc

    df.columns = [str(c).strip() for c in df.columns]
    if "source" not in df.columns or "target" not in df.columns:
        raise ValueError("edges.csv 必须包含 'source' 和 'target' 两列")

    today_str = date.today().isoformat()
    edge_map: dict[tuple[str, str], dict[str, Any]] = {}
    for _, row in df.iterrows():
        src = _clean_str(row.get("source"))
        dst = _clean_str(row.get("target"))
        if not src or not dst or src == dst:
            continue
        rel_type = _clean_str(row.get("relation_type"), "FOLLOWS").upper() or "FOLLOWS"
        weight = _clean_float(row.get("weight"), 1.0)
        if weight <= 0:
            weight = 1.0
        created_at = _clean_str(row.get("created_at"), "2026-01-01") or today_str
        edge_map[(src, dst)] = {
            "source": src,
            "target": dst,
            "relation_type": rel_type,
            "weight": round(weight, 4),
            "created_at": created_at,
        }

    if not edge_map:
        raise ValueError("edges.csv 中未解析到有效的关系边记录")
    return list(edge_map.values())


def parse_users_csv(raw_bytes: bytes) -> list[dict[str, Any]]:
    """解析并标准化 users.csv。"""
    text = _decode_csv_bytes(raw_bytes)
    if not text.strip():
        return []
    try:
        df = pd.read_csv(io.StringIO(text), dtype=str)
    except Exception as exc:
        raise ValueError(f"users.csv 解析失败：{exc}") from exc

    df.columns = [str(c).strip() for c in df.columns]
    if "id" not in df.columns:
        raise ValueError("users.csv 必须包含 'id' 主键列")

    user_map: dict[str, dict[str, Any]] = {}
    for _, row in df.iterrows():
        uid = _clean_str(row.get("id"))
        if not uid:
            continue
        base = make_default_user_dict(uid)
        base["username"] = _clean_str(row.get("username"), uid)
        base["nickname"] = _clean_str(row.get("nickname"), uid)
        base["department"] = _clean_str(row.get("department"), "未分组")
        base["bio"] = _clean_str(row.get("bio"), "")
        base["account_age_days"] = max(0, _clean_int(row.get("account_age_days"), 365))
        base["post_count"] = max(0, _clean_int(row.get("post_count"), 20))
        is_anom = 1 if _clean_int(row.get("is_anomaly"), 0) == 1 else 0
        anom_type = _clean_str(row.get("anomaly_type"), "normal")
        if is_anom == 0:
            anom_type = "normal"
        elif anom_type == "normal" or not anom_type:
            anom_type = "random_bot"
        base["is_anomaly"] = is_anom
        base["anomaly_type"] = anom_type
        user_map[uid] = base

    return list(user_map.values())


def prepare_import_dataset(
    edges_bytes: bytes,
    users_bytes: Optional[bytes] = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """联合解析 users.csv 与 edges.csv，对仅出现在 edges.csv 中的节点自动补齐默认 User 节点。"""
    edges = parse_edges_csv(edges_bytes)
    users = parse_users_csv(users_bytes) if users_bytes else []

    user_map: dict[str, dict[str, Any]] = {u["id"]: u for u in users}
    for edge in edges:
        for endpoint in (edge["source"], edge["target"]):
            if endpoint not in user_map:
                user_map[endpoint] = make_default_user_dict(endpoint)

    return list(user_map.values()), edges
