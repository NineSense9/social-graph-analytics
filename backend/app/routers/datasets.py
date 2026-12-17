from __future__ import annotations

import csv
import io
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Literal, Optional
from urllib.parse import quote

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response

from app.config import get_settings
from app.csv_utils import prepare_import_dataset
from app.engine.features import extract_and_persist_features
from app.engine.pdf_reports import build_graph_overview_pdf
from app.schemas import (
    ImportCsvResponse,
    LoadPresetRequest,
    LoadPresetResponse,
    PresetInfo,
    PresetsListResponse,
    SimpleMessageResponse,
)
from app.storage.manager import get_graph_store

router = APIRouter(prefix="/api/datasets", tags=["Datasets"])


def _inspect_preset_dir(preset_dir: Path) -> Optional[PresetInfo]:
    edges_path = preset_dir / "edges.csv"
    users_path = preset_dir / "users.csv"
    meta_path = preset_dir / "meta.json"

    if not edges_path.is_file():
        return None

    meta: dict = {}
    if meta_path.is_file():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8-sig"))
        except Exception:
            meta = {}

    preset_id = str(meta.get("id") or preset_dir.name)
    name = str(meta.get("name") or preset_dir.name)
    description = str(meta.get("description") or "")

    node_count = meta.get("node_count")
    edge_count = meta.get("edge_count")
    anomaly_count = meta.get("anomaly_count")

    if node_count is None or edge_count is None or anomaly_count is None:
        try:
            edges_bytes = edges_path.read_bytes()
            users_bytes = users_path.read_bytes() if users_path.is_file() else None
            users, edges = prepare_import_dataset(edges_bytes, users_bytes)
            node_count = len(users)
            edge_count = len(edges)
            anomaly_count = sum(1 for u in users if int(u.get("is_anomaly", 0) or 0) == 1)
        except Exception:
            return None

    return PresetInfo(
        id=preset_id,
        name=name,
        description=description,
        node_count=int(node_count),
        edge_count=int(edge_count),
        anomaly_count=int(anomaly_count),
    )


@router.get("/presets", response_model=PresetsListResponse)
def list_presets() -> PresetsListResponse:
    presets_dir = get_settings().presets_dir
    if not presets_dir.is_dir():
        return PresetsListResponse(presets=[])

    subdirs = [d for d in presets_dir.iterdir() if d.is_dir()]
    # 将 campus_social 排在首位便于前端默认展示
    subdirs.sort(key=lambda d: (0 if d.name == "campus_social" else 1, d.name))

    presets: list[PresetInfo] = []
    for sub in subdirs:
        info = _inspect_preset_dir(sub)
        if info is not None:
            presets.append(info)
    return PresetsListResponse(presets=presets)


@router.post("/load-preset", response_model=LoadPresetResponse)
def load_preset(payload: LoadPresetRequest) -> LoadPresetResponse:
    preset_id = payload.preset_id.strip()
    if not preset_id or "/" in preset_id or "\\" in preset_id or ".." in preset_id:
        raise HTTPException(status_code=400, detail="非法的预置数据集 ID")

    presets_dir = get_settings().presets_dir
    target_dir = presets_dir / preset_id
    edges_path = target_dir / "edges.csv"
    users_path = target_dir / "users.csv"

    if not target_dir.is_dir() or not edges_path.is_file():
        raise HTTPException(status_code=404, detail=f"预置数据集 '{preset_id}' 不存在或缺少 edges.csv")

    t0 = time.perf_counter()
    try:
        edges_bytes = edges_path.read_bytes()
        users_bytes = users_path.read_bytes() if users_path.is_file() else None
        users, edges = prepare_import_dataset(edges_bytes, users_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    store = get_graph_store()
    result = store.bulk_import(users, edges, clear_existing=payload.clear_existing)
    extract_and_persist_features(store)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    return LoadPresetResponse(
        message="预置数据集加载完成",
        preset_id=preset_id,
        imported_nodes=result["imported_nodes"],
        imported_edges=result["imported_edges"],
        anomaly_count=result["anomaly_count"],
        elapsed_ms=max(0.1, elapsed_ms),
    )


@router.post("/import-csv", response_model=ImportCsvResponse)
async def import_csv(
    edges_file: UploadFile = File(..., description="社交关系边表 edges.csv"),
    users_file: Optional[UploadFile] = File(None, description="用户节点表 users.csv（选传）"),
    clear_existing: bool = Form(False),
) -> ImportCsvResponse:
    t0 = time.perf_counter()
    edges_bytes = await edges_file.read()
    users_bytes: Optional[bytes] = None
    if users_file is not None and users_file.filename:
        raw_u = await users_file.read()
        if raw_u.strip():
            users_bytes = raw_u

    try:
        users, edges = prepare_import_dataset(edges_bytes, users_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    store = get_graph_store()
    result = store.bulk_import(users, edges, clear_existing=clear_existing)
    extract_and_persist_features(store)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    return ImportCsvResponse(
        message="CSV 数据批量导入成功",
        imported_nodes=result["imported_nodes"],
        imported_edges=result["imported_edges"],
        anomaly_count=result["anomaly_count"],
        elapsed_ms=max(0.1, elapsed_ms),
    )


@router.delete("/clear", response_model=SimpleMessageResponse)
def clear_dataset() -> SimpleMessageResponse:
    store = get_graph_store()
    store.clear_all()
    return SimpleMessageResponse(message="图数据库已清空")


@router.get("/export")
def export_dataset(
    format: Literal["users_csv", "edges_csv", "json", "pdf"] = Query(
        default="pdf",
        description="导出格式：pdf / users_csv / edges_csv / json",
    ),
    dataset_name: str = Query(
        default="当前社交网络图谱",
        description="PDF 报告标题中使用的数据集名称",
    ),
) -> Response:
    """导出当前图数据库中的分析报告 PDF、全量用户表 CSV、关系表 CSV 或完整 JSON。"""
    store = get_graph_store()
    users, edges = store.export_all()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    if format == "pdf":
        pdf_bytes = build_graph_overview_pdf(
            users=users,
            edges=edges,
            storage_mode=store.storage_mode,
            dataset_name=dataset_name or "当前社交网络图谱",
        )
        ascii_name = f"social_graph_report_{stamp}.pdf"
        utf8_name = quote(f"社交图谱分析报告_{stamp}.pdf")
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{ascii_name}"; filename*=UTF-8\'\'{utf8_name}',
            },
        )

    if format == "json":
        payload = {
            "exported_at": datetime.now().isoformat(timespec="seconds"),
            "storage_mode": store.storage_mode,
            "node_count": len(users),
            "edge_count": len(edges),
            "nodes": users,
            "edges": edges,
        }
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        return Response(
            content=body,
            media_type="application/json; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="social_graph_{stamp}.json"',
            },
        )

    buf = io.StringIO()
    if format == "users_csv":
        fieldnames = [
            "id",
            "username",
            "nickname",
            "department",
            "bio",
            "account_age_days",
            "post_count",
            "is_anomaly",
            "anomaly_type",
            "degree",
            "in_degree",
            "out_degree",
            "in_out_ratio",
            "clustering_coef",
            "pagerank",
            "avg_neighbor_degree",
            "reciprocity",
            "anomaly_score",
            "predicted_anomaly",
        ]
        writer = csv.DictWriter(buf, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for u in users:
            writer.writerow(u)
        filename = f"social_graph_users_{stamp}.csv"
    else:
        fieldnames = ["source", "target", "relation_type", "weight", "created_at"]
        writer = csv.DictWriter(buf, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for e in edges:
            writer.writerow(e)
        filename = f"social_graph_edges_{stamp}.csv"

    # Prepend UTF-8 BOM so Microsoft Excel renders Chinese characters cleanly
    csv_bytes = ("\ufeff" + buf.getvalue()).encode("utf-8")
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )
