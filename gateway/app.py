"""
FastAPI 应用入口
---------------
创建 FastAPI 实例，注册路由和中间件，挂载 LangGraph API 路由。
"""
import sys
import io

# ── 系统编码统一 UTF-8（Windows 默认 GBK → 强制 UTF-8）──
if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
import json
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import Response
from starlette.responses import JSONResponse


class SnowflakeEncoder(json.JSONEncoder):
    """后端 int → 前端 string：id / *_id / *_sf 字段值自动转字符串。"""
    def encode(self, o):
        return super().encode(self._convert(o))

    def iterencode(self, o, _one_shot=False):
        return super().iterencode(self._convert(o), _one_shot)

    def _convert(self, o, _key=""):
        if isinstance(o, dict):
            return {k: self._convert(v, _key=k) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [self._convert(v, _key=_key) for v in o]
        if isinstance(o, int):
            if o > 9007199254740991:
                return str(o)
            if _key and _key.endswith(("id", "_id", "_sf")):
                return str(o)
        return o


class SafeJSONResponse(JSONResponse):
    def render(self, content) -> bytes:
        return json.dumps(content, cls=SnowflakeEncoder, ensure_ascii=False).encode("utf-8")

from gateway.routes import aisupport_routes, langgraph_routes, page_routes, chat_routes, ontology_routes, datamanage_routes, reasoning_routes, quality_routes, sys_routes, pipeline_routes, pipeline_flow_routes, project_routes, alpine_routes, openai_routes, governance_routes, runtime_log_routes, mcp_routes
from gateway.middleware.auth import AuthMiddleware
from gateway.middleware.logging import LoggingMiddleware
from gateway.middleware.rate_limiter import RateLimiterMiddleware
from config.settings import get_settings


def create_app() -> FastAPI:
    """创建并配置 FastAPI 应用实例。"""
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        """应用生命周期：启动时初始化数据库连接，关闭时释放。"""
        from infrastructure.graph.neo4j import create_driver, close_driver, ensure_ontology_generation_constraints
        from infrastructure.db.sqlite_db import create_sqlite_db
        from common.utils.logger import get_logger

        logger = get_logger(__name__)

        # ── 图数据库（Memgraph / Neo4j）──
        try:
            await create_driver(
                uri=settings.neo4j_uri,
                user=settings.neo4j_user,
                password=settings.neo4j_password or "",
            )
            await ensure_ontology_generation_constraints()
            logger.info("Graph DB driver initialized", extra={"uri": settings.neo4j_uri})
        except Exception as e:
            logger.warning("Graph DB driver init failed — ontology API will be unavailable", extra={"error": str(e)})

        # ── SQLite ──
        await create_sqlite_db()
        # 初始化数据库抽象层（工厂单例）
        from infrastructure.db.db_driver import get_driver
        get_driver()
        logger.info("SQLite database initialized (backend: %s)", get_driver().db_type if hasattr(get_driver(), 'db_type') else "sqlite")
        app.state.db_backend = "sqlite"

        # ── ChromaDB 向量数据库 ──
        try:
            from infrastructure.chromadb.default_db import init_default_collections
            init_default_collections()
            logger.info("ChromaDB default collections initialized")
        except Exception as e:
            logger.warning("ChromaDB init failed — vector features will be unavailable", extra={"error": str(e)})

        yield

        from infrastructure.db.db_driver import reset_driver
        reset_driver()
        await close_driver()

    app = FastAPI(
        title="LangGraph Cluster Gateway",
        description="面向集群部署的 LangChain/LangGraph 智能服务网关",
        version="1.0.0",
        default_response_class=SafeJSONResponse,
        docs_url="/api-docs" if settings.debug else None,
        redoc_url="/redoc" if settings.debug else None,
        lifespan=lifespan,
    )

    # CORS 中间件
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # 自定义中间件（按逆序添加，即最先添加的最后执行）
    app.add_middleware(AuthMiddleware)
    app.add_middleware(RateLimiterMiddleware)
    app.add_middleware(LoggingMiddleware)

    # 注册 API 路由
    app.include_router(langgraph_routes.router, prefix="/api/v1")
    app.include_router(chat_routes.router, prefix="/api/v1")
    app.include_router(ontology_routes.router, prefix="/api/v1")
    app.include_router(datamanage_routes.router, prefix="/api/v1")
    app.include_router(reasoning_routes.router)
    app.include_router(quality_routes.router)
    app.include_router(sys_routes.router, prefix="/api/v1")
    app.include_router(pipeline_routes.router, prefix="/api/v1")
    app.include_router(pipeline_flow_routes.router, prefix="/api/v1")
    app.include_router(project_routes.router, prefix="/api/v1")
    app.include_router(alpine_routes.router, prefix="/api/v1")
    app.include_router(governance_routes.router, prefix="/api/v1")
    app.include_router(runtime_log_routes.router, prefix="/api/v1")
    app.include_router(mcp_routes.router, prefix="/api/v1")
    app.include_router(aisupport_routes.router, prefix="/api/v1")
    # 对外 OpenAI 兼容接口（/v1/ 前缀免鉴权，供外部 DeepSeek harness 直连）
    app.include_router(openai_routes.router, prefix="/v1")

    # 页面路由 & 静态文件
    app.include_router(page_routes.router)
    # [FEAT] 前端工具静态资源 — 必须在 /static 前注册，否则被 /static 拦截
    app.mount("/static/components", StaticFiles(directory="webAPP/templates/components"), name="static-components")
    app.mount("/static/sys", StaticFiles(directory="webAPP/sys"), name="static-sys")
    app.mount("/static/tool", StaticFiles(directory="webAPP/tool"), name="static-tool")
    app.mount("/static/pages-js", StaticFiles(directory="webAPP/templates/js"), name="static-pages-js")
    app.mount("/static", StaticFiles(directory="webAPP/static"), name="static")

    return app


app = create_app()

# 调试时通过 launch.json module:uvicorn 启动，注释掉手动 uvicorn.run 避免端口冲突
# if __name__ == "__main__":
#     uvicorn.run(
#         "gateway.app:app",
#         host="0.0.0.0",
#         port=8000,
#         reload=False,
#     )
