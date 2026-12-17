# 面向社交网络的图数据管理与分析系统 (Social Graph Analytics)

基于图数据库 **Neo4j**、**FastAPI** 与 **Vue 3** 构建的社交网络图数据管理、交互式可视化及异常节点检测评估系统。

## 核心功能模块

1. **图数据导入与存储管理**：支持社交网络用户节点及关系 CSV 数据批量导入与校验，持久化存储至 Neo4j 图数据库。
2. **节点与关系查询管理**：支持用户节点与关系边的增、删、改、查，以及好友列表、共同好友、两用户间最短路径、$N$ 跳邻居等图关系查询。
3. **社交网络交互式可视化**：支持关系网络拓扑图渲染、缩放拖拽、点击查看节点详细属性及子图探索。
4. **节点异常检测与方法对比**：自动提取节点度中心性、局部聚类系数、PageRank 等多维图结构特征，支持统计类方法（Z-score / LOF）与机器学习方法（Isolation Forest 等）识别异常账号并进行对比分析。
5. **检测效果量化评估**：支持异常样本注入实验，基于 Precision、Recall、F1-Score 输出评估报告、异常得分排行榜，并在图谱中高亮标记异常节点。

## 技术栈规划

- **后端与算法**：Python 3.10+ / FastAPI / Neo4j Python Driver / NetworkX / scikit-learn / Pandas
- **图数据库**：Neo4j Community Edition 5.x（辅以 SQLite 存储任务与评估记录）
- **前端与可视化**：Vue 3 / Vite / Element Plus / ECharts

## 目录结构规划

```text
social-graph-analytics/
├── backend/          # FastAPI 后端服务与图异常检测算法模块
├── frontend/         # Vue 3 + ECharts 前端交互界面
├── data/             # 示例社交网络 CSV 数据集与异常注入输出
└── scripts/          # 数据预处理、异常节点注入与实验评估脚本
```
