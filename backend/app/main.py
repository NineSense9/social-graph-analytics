from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from neo4j.exceptions import Neo4jError, ServiceUnavailable, SessionExpired

from app.config import get_settings
from app.routers import anomaly, datasets, graph, query, reports, system
from app.storage.manager import get_store_manager


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title="面向社交网络的图数据管理与分析系统 API",
        description="基于 Neo4j 5 + FastAPI + NetworkX + Scikit-learn 的社交网络管理、多跳查询与多模型异常检测引擎",
        version="1.0.0",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = []
        for err in exc.errors():
            loc = ".".join(str(x) for x in err.get("loc", []) if x != "body")
            msg = err.get("msg", "格式不合法")
            errors.append(f"{loc}: {msg}" if loc else msg)
        detail = "请求参数校验失败：" + "；".join(errors)
        return JSONResponse(status_code=400, content={"detail": detail})

    @application.exception_handler(ServiceUnavailable)
    @application.exception_handler(SessionExpired)
    @application.exception_handler(Neo4jError)
    async def neo4j_exception_handler(_: Request, exc: Exception) -> JSONResponse:
        get_store_manager().handle_store_failure(exc)
        return JSONResponse(
            status_code=500,
            content={"detail": f"图数据库操作异常（已自动触发高可用检查）：{exc}"},
        )

    @application.exception_handler(Exception)
    async def generic_exception_handler(_: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=500,
            content={"detail": f"服务器内部错误：{exc}"},
        )

    application.include_router(system.router)
    application.include_router(datasets.router)
    application.include_router(graph.router)
    application.include_router(query.router)
    application.include_router(anomaly.router)
    application.include_router(reports.router)

    @application.get("/")
    def root() -> dict[str, str]:
        return {
            "service": "面向社交网络的图数据管理与分析系统后端",
            "docs": "/docs",
            "health": "/api/system/health",
        }

    return application


app = create_app()
