from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

# 仓库根目录: e:\Software\毕设1
ROOT_DIR = Path(__file__).resolve().parents[2]
# 预置数据集目录: e:\Software\毕设1\data\presets
PRESETS_DIR = Path(__file__).resolve().parents[2] / "data" / "presets"


def _resolve_env_files() -> tuple[str, ...]:
    """优先读取根目录 .env，若不存在则回退读取 .env.example。"""
    files: list[str] = []
    env_example = ROOT_DIR / ".env.example"
    env_primary = ROOT_DIR / ".env"
    if env_example.exists():
        files.append(str(env_example))
    if env_primary.exists():
        files.append(str(env_primary))
    return tuple(files)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_resolve_env_files(),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    NEO4J_URI: str = "bolt://127.0.0.1:7687"
    NEO4J_USER: str = "neo4j"
    NEO4J_PASSWORD: str = "socialgraph123"
    NEO4J_DATABASE: str = "neo4j"

    BACKEND_HOST: str = "0.0.0.0"
    BACKEND_PORT: int = 8000
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [item.strip() for item in self.CORS_ORIGINS.split(",") if item.strip()]
        return origins or ["*"]

    @property
    def presets_dir(self) -> Path:
        return PRESETS_DIR


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
