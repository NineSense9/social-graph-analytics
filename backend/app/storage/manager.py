from __future__ import annotations

import logging
import socket
import threading
import time
from typing import Optional
from urllib.parse import urlparse

from neo4j.exceptions import Neo4jError, ServiceUnavailable, SessionExpired

from app.config import Settings, get_settings
from app.storage.base import BaseGraphStore
from app.storage.memory_store import MemoryGraphStore
from app.storage.neo4j_store import Neo4jGraphStore

logger = logging.getLogger(__name__)


def _parse_host_port(uri: str) -> tuple[str, int]:
    parsed = urlparse(uri)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 7687
    return host, port


def _tcp_port_open(host: str, port: int, timeout: float = 0.08) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


class DualEngineStoreManager:
    """Neo4j 主存储 + 内存图无缝回退与自动恢复双擎管理器。

    - 若 Neo4j 7687 端口在线且认证通过，100% 走真实 Neo4j 5 图数据库 (`storage_mode="neo4j"`).
    - 若 Neo4j 离线（如单元测试环境或容器启动间隙），无缝回退至 `MemoryGraphStore` (`storage_mode="memory_fallback"`).
    - 后续请求或健康检查探测到 Neo4j 恢复在线时，自动热切换回 `Neo4jGraphStore`（若 Neo4j 为空库且内存中已有缓存图数据，自动同步导入）.
    """

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self._settings = settings or get_settings()
        self._lock = threading.RLock()
        self._memory_store = MemoryGraphStore()
        self._neo4j_store: Optional[Neo4jGraphStore] = None
        self._last_probe_ts: float = 0.0
        self._probe_interval_sec: float = 2.0
        self._try_activate_neo4j(force=True)

    @property
    def neo4j_uri(self) -> str:
        return self._settings.NEO4J_URI

    def _try_activate_neo4j(self, force: bool = False) -> bool:
        with self._lock:
            if self._neo4j_store is not None:
                if not force:
                    return True
                if self._neo4j_store.is_connected():
                    return True
                logger.warning("Neo4j 连接已断开，自动回退至内存图存储引擎")
                self._neo4j_store.close()
                self._neo4j_store = None

            now = time.monotonic()
            if not force and (now - self._last_probe_ts) < self._probe_interval_sec:
                return False
            self._last_probe_ts = now

            host, port = _parse_host_port(self._settings.NEO4J_URI)
            if not _tcp_port_open(host, port, timeout=0.08):
                return False

            try:
                store = Neo4jGraphStore(
                    uri=self._settings.NEO4J_URI,
                    user=self._settings.NEO4J_USER,
                    password=self._settings.NEO4J_PASSWORD,
                    database=self._settings.NEO4J_DATABASE,
                )
                # 若 Neo4j 刚启动为空库，而内存回退层已加载了数据，自动同步过去保持无缝体验
                neo_counts = store.get_counts()
                mem_counts = self._memory_store.get_counts()
                if neo_counts["node_count"] == 0 and mem_counts["node_count"] > 0:
                    mem_users, mem_edges = self._memory_store.export_all()
                    store.bulk_import(mem_users, mem_edges, clear_existing=False)
                    store.batch_update_user_features(mem_users)
                    store.batch_update_predictions(mem_users)
                self._neo4j_store = store
                logger.info("已成功连接并切换至 Neo4j 5 主存储引擎 (%s)", self._settings.NEO4J_URI)
                return True
            except Exception as exc:
                logger.warning("Neo4j 握手失败 (%s)，继续使用 MemoryGraphStore", exc)
                self._neo4j_store = None
                return False

    def get_store(self, force_probe: bool = False) -> BaseGraphStore:
        with self._lock:
            self._try_activate_neo4j(force=force_probe)
            if self._neo4j_store is not None:
                return self._neo4j_store
            return self._memory_store

    def handle_store_failure(self, exc: Exception) -> BaseGraphStore:
        """当运行期 Neo4j 意外中断时降级回退到内存图引擎。"""
        if isinstance(exc, (ServiceUnavailable, SessionExpired, Neo4jError, OSError)):
            with self._lock:
                if self._neo4j_store is not None:
                    self._neo4j_store.close()
                    self._neo4j_store = None
                return self._memory_store
        raise exc


_manager_singleton: Optional[DualEngineStoreManager] = None
_manager_lock = threading.Lock()


def get_store_manager() -> DualEngineStoreManager:
    global _manager_singleton
    if _manager_singleton is None:
        with _manager_lock:
            if _manager_singleton is None:
                _manager_singleton = DualEngineStoreManager()
    return _manager_singleton


def get_graph_store(force_probe: bool = False) -> BaseGraphStore:
    return get_store_manager().get_store(force_probe=force_probe)
