# Social Graph Management & GAD Backend

面向社交网络的图数据管理与分析系统后端服务（FastAPI + Neo4j 5 + NetworkX + Scikit-learn）。

## 启动服务

```powershell
cd backend
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

## 运行单元测试

```powershell
cd backend
uv run pytest -v
```
