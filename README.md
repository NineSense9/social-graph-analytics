# 面向社交网络的图数据管理与分析系统 (Social Graph Analytics)

基于 **Neo4j 5** 图数据库、**FastAPI**、**NetworkX / scikit-learn** 与 **Vue 3 + Cytoscape.js + ECharts** 构建的社交网络图数据存储管理、交互式拓扑可视化及多模型异常节点检测评估系统。

---

## 一、 核心功能（完整对应毕设任务书五项要求）

1. **用户关系数据的导入与存储管理**
   - 支持双表（`users.csv` + `edges.csv`）或单关系表（`edges.csv`，自动补全端点节点）批量上传，基于 Neo4j Cypher `UNWIND` 批处理高速导入并维护唯一性约束。
   - 内置 **3 套开箱即用的预置基准数据集**（一键切换加载）：
     - `campus_social`：中文校园社交网络（318 节点 / 2,261 边，含 6 个院系社群及预注入的 18 个三类典型异常账号）。
     - `campus_social_clean`：中文校园纯净社交网络（300 节点 / 1,691 边，无预置异常，供现场演示在线异常注入）。
     - `snap_facebook`：斯坦福 **SNAP `ego-Facebook`** 真实社交拓扑子图（1,050 节点 / 8,848 边 / 50 异常节点，用于大规模算法与多跳性能评测）。

2. **用户节点与关系的增、删、改、查**
   - 支持用户节点与关注/好友关系的分页检索、多条件筛选、新增、属性编辑与级联删除。
   - 内置 **4 类社交图专项查询**（均实时返回毫秒级查询耗时并联动图谱高亮）：
     - **好友列表查询**（全部关联 / 单向关注 / 粉丝 / 双向互关）
     - **共同好友查询**（自动识别并高亮连接两用户的桥梁节点）
     - **两用户间最短路径查询**（基于 `shortestPath`，支持有向/无向切换与路径链路面包屑导航）
     - **$N$ 跳邻居探索**（支持 $1\sim4$ 跳社交圈分层着色扩散分析）

3. **社交网络的交互式可视化工作台**
   - 基于 **Cytoscape.js** 实现高性能图谱画布，支持滚轮缩放、画布拖拽、节点拖拽、画布内搜索直达定位、4 种拓扑布局切换（CoSE 力导向 / 同心圆 / 环形 / 层级）、节点尺寸按度数或 PageRank 动态映射，以及 **2.5x 高清 PNG 论文插图一键导出**。
   - 点击任意节点即可展开右侧属性与 **6 维图拓扑结构特征**详情抽屉，并支持一键设为查询起点/终点。

4. **多维图结构特征提取与节点异常检测对比**
   - 自动提取 6 维拓扑特征并回写图数据库：**节点总度数**、**入/出度失衡比**、**局部聚类系数**、**PageRank 重要度**、**邻居平均度**、**双向互关率**。
   - 同时实现 **2 种统计/密度方法**与 **2 种机器学习方法**进行同场对比：
     - 统计与密度类：**多维统计 Z-Score**、**局部离群因子（LOF）**
     - 机器学习类：**孤立森林（Isolation Forest）**、**谱图拓扑嵌入 + 孤立森林（Spectral Embedding + IF）**

5. **检测效果量化评估与图谱异常高亮**
   - 参考 **NeurIPS 2022 BOND (`PyGOD`)** 结构异常注入协议，支持在线按比例注入三类典型异常模式：**刷粉营销号（`spammer`）**、**水军互关团伙（`clique`）**、**跨社群随机机器号（`random_bot`）**。
   - 自动计算 `Precision`、`Recall`、`F1-Score`、`ROC-AUC` 及分异常模式召回率，通过 **ECharts 三联评估图**可视化对比，输出 **Top-K 异常分数排行榜**（支持 `TP / FP / FN` 判定标记），点击榜单任意行即可跨页跳转至图谱工作台并以**红色脉冲光圈高亮聚焦**对应异常节点。

---

## 二、 项目目录结构

```text
social-graph-analytics/
├── start_dev.ps1               # Windows PowerShell 一键启动脚本 (Neo4j + FastAPI + Vue 3)
├── docker-compose.yml          # Neo4j 5 Community 容器编排配置
├── .env.example                # 环境变量配置模板
├── docs/
│   ├── api_contract.md         # 前后端与数据层统一 REST API 契约规范
│   └── experiments/            # 毕业论文第六章三大对比与消融实验实测 CSV 及汇总报告
├── data/
│   └── presets/                # 三套标准预置数据集 (campus_social / clean / snap_facebook)
├── scripts/
│   ├── build_datasets.py       # 预置社交数据集构造与三模式异常注入脚本
│   └── run_thesis_benchmarks.py# 毕业论文三大实验（多算法对比/特征消融/Neo4j vs SQL多跳耗时）跑分脚本
├── backend/                    # FastAPI 后端与图异常检测算法引擎 (uv 管理)
│   ├── app/
│   │   ├── engine/             # 6 维拓扑特征提取、在线异常注入器、四算法对比评估引擎
│   │   ├── storage/            # Neo4j 5 Cypher 主存储引擎 + 内存图高可用回退适配器
│   │   └── routers/            # system / datasets / graph / query / anomaly 五大路由模块
│   └── tests/test_api.py       # 全接口与算法自动化单元测试套件
└── frontend/                   # Vue 3.5 + TypeScript + Element Plus + Cytoscape + ECharts 前端工作台
    └── src/
        ├── components/         # GraphCanvas 交互画布、UserEditDialog 等核心组件
        └── views/              # 图谱查询工作台、数据导入与 CRUD 中心、异常检测对比评估中心
```

---

## 三、 快速启动指南

### 方式一：Windows 一键启动（推荐）

在仓库根目录打开 PowerShell 执行：

```powershell
.\start_dev.ps1
```

脚本会自动检测并拉起本地 Neo4j 5（端口 `7687` / `7474`）、FastAPI 后端（端口 `8000`）与 Vue 3 前端工作台（端口 `5173`）。

### 方式二：分步手动启动

1. **启动 Neo4j 5 图数据库**（任选 Docker 或本地 Neo4j 服务，默认账号 `neo4j` / 密码 `socialgraph123`）：
   ```powershell
   docker compose up -d
   ```
2. **启动 FastAPI 后端服务**：
   ```powershell
   cd backend
   uv sync
   uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
   ```
3. **启动 Vue 3 前端开发服务器**：
   ```powershell
   cd frontend
   npm install
   npm run dev
   ```

启动后浏览器访问：**`http://127.0.0.1:5173`**（后端交互式 Swagger 文档位于 `http://127.0.0.1:8000/docs`）。

---

## 四、 测试与论文实验复现命令

```powershell
# 1. 重新构建三套标准预置数据集
python scripts/build_datasets.py

# 2. 运行后端全量自动化测试
cd backend
uv run pytest -v

# 3. 运行毕业论文第六章三大对比实验并导出 CSV 与 Markdown 报告至 docs/experiments/
..\backend\.venv\Scripts\python.exe ..\scripts\run_thesis_benchmarks.py

# 4. 前端 TypeScript 类型检查与生产构建
cd ..\frontend
npm run build
```
