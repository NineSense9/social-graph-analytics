from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.engine.pdf_reports import (
    build_anomaly_report_pdf,
    build_query_report_pdf,
    build_user_dossier_pdf,
)
from app.storage.manager import get_graph_store

router = APIRouter(prefix="/api/reports", tags=["Reports"])


def _pdf_response(pdf_bytes: bytes, ascii_prefix: str, cn_prefix: str) -> Response:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    ascii_name = f"{ascii_prefix}_{stamp}.pdf"
    utf8_name = quote(f"{cn_prefix}_{stamp}.pdf")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{ascii_name}"; filename*=UTF-8\'\'{utf8_name}',
        },
    )


class AnomalyPdfRequest(BaseModel):
    dataset_name: str = "当前数据集"
    result: dict[str, Any] = Field(..., description="异常检测接口返回结果")


class QueryPdfRequest(BaseModel):
    query_type: Literal["path", "friends", "nhop"]
    title: str
    subtitle: str = ""
    dataset_name: str = "当前数据集"
    query_time_ms: float = 0.0
    cypher: str = ""
    data: dict[str, Any] = Field(default_factory=dict)


@router.post("/anomaly-pdf")
def export_anomaly_pdf(payload: AnomalyPdfRequest) -> Response:
    """将当前异常检测多模型评估结果、图表与 Top-25 榜单导出为可读 PDF 报告。"""
    pdf_bytes = build_anomaly_report_pdf(payload.result, dataset_name=payload.dataset_name or "当前数据集")
    return _pdf_response(pdf_bytes, "anomaly_report", "社交网络异常检测报告")


@router.post("/query-pdf")
def export_query_pdf(payload: QueryPdfRequest) -> Response:
    """将当前最短路径、好友列表或 N 跳邻居查询结果导出为可读 PDF 报告。"""
    pdf_bytes = build_query_report_pdf(payload.model_dump())
    cn_map = {
        "path": "最短路径查询报告",
        "friends": "好友关系查询报告",
        "nhop": "多跳邻居扩散报告",
    }
    return _pdf_response(
        pdf_bytes,
        f"query_{payload.query_type}_report",
        cn_map.get(payload.query_type, "关系查询报告"),
    )


@router.get("/user-pdf/{user_id}")
def export_user_dossier_pdf(
    user_id: str,
    dataset_name: str = Query(default="当前数据集", description="数据集名称"),
) -> Response:
    """导出指定用户的社交圈结构体检报告 PDF。"""
    store = get_graph_store()
    detail = store.get_user_detail(user_id)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"用户 '{user_id}' 不存在")
    all_users, _ = store.export_all()
    pdf_bytes = build_user_dossier_pdf(detail=detail, all_users=all_users, dataset_name=dataset_name or "当前数据集")
    nick = str(detail.get("user", {}).get("nickname") or user_id)
    safe_uid = "".join(ch if ch.isalnum() or ch in ("_", "-") else "_" for ch in user_id)
    return _pdf_response(pdf_bytes, f"user_dossier_{safe_uid}", f"个人社交圈体检报告_{nick}")
