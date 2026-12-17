# 前后端与数据层统一接口契约 (API Contract v1.0)

本文档为 `scripts/`（数据工程）、`backend/`（FastAPI 服务）与 `frontend/`（Vue 3 工作台）三路并行开发的唯一数据契约标准。所有模块必须严格遵循本文档定义的字段名、路径与状态格式。

---

## 1. 基础约定

- **后端 Base URL**：`http://127.0.0.1:8000`（前端 Vite 配置 `/api` 代理转发至 `http://127.0.0.1:8000`）
- **API 路由前缀**：`/api`
- **错误响应格式**：HTTP `400` / `404` / `500`，JSON 体统一为 `{ "detail": "可读的中文错误描述" }`

---

## 2. 标准 CSV 数据集字段规范

预置数据集存放于 `data/presets/<preset_id>/` 目录下，每个预置数据集包含 `users.csv`、`edges.csv` 和 `meta.json`。

### 2.1 `users.csv`（用户节点表）
| 列名 | 类型 | 必填 | 默认值 | 说明 |
| :--- | :--- | :--- | :--- | :--- |
| `id` | string | 是 | - | 节点唯一主键，如 `"U0001"`、`"FB_102"` |
| `username` | string | 否 | 同 `id` | 账号标识，如 `"lin_yu"` |
| `nickname` | string | 否 | 同 `id` | 显示昵称，如 `"林宇"` |
| `department` | string | 否 | `"未分组"` | 所属社群/院系/圈子，如 `"计算机学院"`、`"社群A"` |
| `bio` | string | 否 | `""` | 个人简介 |
| `account_age_days` | int | 否 | `365` | 注册天数 |
| `post_count` | int | 否 | `20` | 发帖/动态数量 |
| `is_anomaly` | int | 否 | `0` | 真实异常标签：`0` 正常用户，`1` 异常节点（Ground Truth） |
| `anomaly_type` | string | 否 | `"normal"` | `"normal"` \| `"spammer"`（刷粉营销号）\| `"clique"`（水军互关团伙）\| `"random_bot"`（跨社群随机号） |

### 2.2 `edges.csv`（社交关系边表）
| 列名 | 类型 | 必填 | 默认值 | 说明 |
| :--- | :--- | :--- | :--- | :--- |
| `source` | string | 是 | - | 起始用户 `id` |
| `target` | string | 是 | - | 目标用户 `id` |
| `relation_type` | string | 否 | `"FOLLOWS"` | 关系类型，如 `"FOLLOWS"` 或 `"FRIEND"` |
| `weight` | float | 否 | `1.0` | 互动权重 |
| `created_at` | string | 否 | `"2026-01-01"` | 建立关系日期 |

> 兼容性要求：若用户仅上传 `edges.csv`（未提供 `users.csv`），后端需自动提取去重后的 `source` / `target` 创建基础 `User` 节点。

---

## 3. 通用图谱数据结构 `GraphData`

所有图谱可视化与图查询接口统一返回以下 `GraphData` 结构（或将其嵌套在 `graph` 字段中）：

```json
{
  "nodes": [
    {
      "id": "U0001",
      "username": "lin_yu",
      "nickname": "林宇",
      "department": "计算机学院",
      "bio": "图计算爱好者",
      "account_age_days": 620,
      "post_count": 85,
      "is_anomaly": 0,
      "anomaly_type": "normal",
      "degree": 16,
      "in_degree": 9,
      "out_degree": 7,
      "in_out_ratio": 0.8,
      "clustering_coef": 0.4167,
      "pagerank": 0.00421,
      "avg_neighbor_degree": 18.5,
      "reciprocity": 0.625,
      "anomaly_score": 0.142,
      "predicted_anomaly": 0,
      "hop_distance": 0,
      "role": "normal"
    }
  ],
  "edges": [
    {
      "id": "U0001->U0002",
      "source": "U0001",
      "target": "U0002",
      "relation_type": "FOLLOWS",
      "weight": 1.0,
      "created_at": "2026-02-10",
      "is_highlighted": false
    }
  ],
  "meta": {
    "query_time_ms": 9.8,
    "total_nodes_in_db": 318,
    "total_edges_in_db": 1520,
    "returned_nodes": 120,
    "returned_edges": 340,
    "truncated": false,
    "path_node_ids": [],
    "highlight_node_ids": [],
    "hop_length": null,
    "summary": "共返回 120 个节点与 340 条关系"
  }
}
```
- `node.role` 枚举值：`"normal"` | `"center"` | `"start"` | `"end"` | `"common_friend"` | `"path_node"` | `"neighbor"`

---

## 4. 接口详细定义

### 4.1 系统状态与概览 (`/api/system`)

#### `GET /api/system/health`
返回服务与 Neo4j 连通状态：
```json
{
  "status": "ok",
  "neo4j_connected": true,
  "storage_mode": "neo4j",
  "neo4j_uri": "bolt://127.0.0.1:7687",
  "node_count": 318,
  "edge_count": 1520,
  "anomaly_count": 18
}
```

#### `GET /api/system/stats`
返回全图统计看板数据：
```json
{
  "node_count": 318,
  "edge_count": 1520,
  "anomaly_count": 18,
  "predicted_anomaly_count": 19,
  "avg_degree": 9.56,
  "density": 0.0151,
  "departments": [
    { "name": "计算机学院", "count": 64 }
  ],
  "anomaly_breakdown": {
    "normal": 300,
    "spammer": 7,
    "clique": 6,
    "random_bot": 5
  }
}
```

---

### 4.2 数据导入与预置数据集管理 (`/api/datasets`)

#### `GET /api/datasets/presets`
返回 `data/presets/` 下可用的预置数据集列表：
```json
{
  "presets": [
    {
      "id": "campus_social",
      "name": "中文校园社交网络（含预注入异常）",
      "description": "300 名校园用户与 18 个三类典型异常账号，含院系社群结构，适合开箱演示",
      "node_count": 318,
      "edge_count": 1680,
      "anomaly_count": 18
    }
  ]
}
```

#### `POST /api/datasets/load-preset`
请求体：
```json
{
  "preset_id": "campus_social",
  "clear_existing": true
}
```
响应体：
```json
{
  "message": "预置数据集加载完成",
  "preset_id": "campus_social",
  "imported_nodes": 318,
  "imported_edges": 1680,
  "anomaly_count": 18,
  "elapsed_ms": 185.4
}
```

#### `POST /api/datasets/import-csv`
`multipart/form-data` 表单参数：
- `edges_file`: `File`（必传，`edges.csv`）
- `users_file`: `File`（选传，`users.csv`）
- `clear_existing`: `bool`（选传，默认 `false`）

响应体：
```json
{
  "message": "CSV 数据批量导入成功",
  "imported_nodes": 318,
  "imported_edges": 1680,
  "anomaly_count": 18,
  "elapsed_ms": 210.6
}
```

#### `DELETE /api/datasets/clear`
清空当前图数据库全部节点和关系：
```json
{
  "message": "图数据库已清空"
}
```

---

### 4.3 用户节点与关系 CRUD (`/api/graph`)

#### `GET /api/graph/subgraph`
Query 参数：
- `limit`: `int = 250`（范围 `20..1000`）
- `department`: `str = ""`（按社群/院系筛选）
- `prioritize_anomalies`: `bool = true`（大图采样时优先保留异常节点及其关联边，确保全局可视）

响应体：`GraphData`

#### `GET /api/graph/users`
Query 参数：`page=1`, `page_size=15`, `keyword=""`, `department=""`, `anomaly_filter="all"`（`"all"` | `"gt_anomaly"` | `"pred_anomaly"` | `"normal"`）
响应体：
```json
{
  "items": [ /* User 节点对象列表（字段同 GraphData.nodes 项） */ ],
  "total": 318,
  "page": 1,
  "page_size": 15
}
```

#### `GET /api/graph/users/{user_id}`
返回单个用户完整详情、结构特征与一度关联列表：
```json
{
  "user": { /* User 节点完整属性与 6 维图特征 */ },
  "following": [ { "id": "U0002", "nickname": "陈晨", "department": "计算机学院", "is_mutual": true } ],
  "followers": [ { "id": "U0003", "nickname": "王磊", "department": "数学学院", "is_mutual": false } ],
  "mutual_count": 6
}
```

#### `POST /api/graph/users`
请求体：
```json
{
  "id": "U0999",
  "username": "new_user",
  "nickname": "测试新用户",
  "department": "计算机学院",
  "bio": "新注册用户",
  "account_age_days": 30,
  "post_count": 5,
  "is_anomaly": 0,
  "anomaly_type": "normal"
}
```
响应体：创建后的 `User` 节点对象。

#### `PUT /api/graph/users/{user_id}`
请求体（允许部分更新）：`nickname`, `username`, `department`, `bio`, `account_age_days`, `post_count`, `is_anomaly`, `anomaly_type`。
响应体：更新后的 `User` 节点对象。

#### `DELETE /api/graph/users/{user_id}`
级联删除该用户及其关联边。响应体：`{ "message": "用户已删除", "deleted_id": "U0999" }`。

#### `GET /api/graph/edges`
Query 参数：`page=1`, `page_size=15`, `source=""`, `target=""`, `keyword=""`
响应体：
```json
{
  "items": [
    {
      "id": "U0001->U0002",
      "source": "U0001",
      "source_nickname": "林宇",
      "target": "U0002",
      "target_nickname": "陈晨",
      "relation_type": "FOLLOWS",
      "weight": 1.0,
      "created_at": "2026-02-10"
    }
  ],
  "total": 1680,
  "page": 1,
  "page_size": 15
}
```

#### `POST /api/graph/edges`
请求体：
```json
{
  "source": "U0001",
  "target": "U0005",
  "relation_type": "FOLLOWS",
  "weight": 1.0
}
```
响应体：创建/更新后的边对象。

#### `DELETE /api/graph/edges`
Query 参数：`source=U0001&target=U0005`
响应体：`{ "message": "关系已删除" }`

---

### 4.4 四类社交图关系专项查询 (`/api/query`)

#### 1) 好友列表查询：`GET /api/query/friends`
Query 参数：`user_id`（必填）, `direction="all"`（`"all"` | `"outgoing"` | `"incoming"` | `"mutual"`）
响应体：
```json
{
  "graph": { /* GraphData，中心节点 role="center"，好友 role="neighbor" */ },
  "friends": [
    { "id": "U0002", "nickname": "陈晨", "department": "计算机学院", "direction": "mutual", "degree": 14 }
  ]
}
```

#### 2) 共同好友查询：`GET /api/query/common-friends`
Query 参数：`user_a`（必填）, `user_b`（必填）
响应体：
```json
{
  "graph": { /* GraphData，user_a role="start", user_b role="end", 共同好友 role="common_friend", meta.highlight_node_ids 为共同好友 ID 列表 */ },
  "common_friends": [
    { "id": "U0010", "nickname": "赵敏", "department": "计算机学院", "degree": 22 }
  ]
}
```

#### 3) 最短路径查询：`GET /api/query/shortest-path`
Query 参数：`user_a`（必填）, `user_b`（必填）, `max_hops=8`, `directed=false`
响应体：
```json
{
  "reachable": true,
  "hop_length": 3,
  "path_nodes": [
    { "id": "U0001", "nickname": "林宇" },
    { "id": "U0010", "nickname": "赵敏" },
    { "id": "U0042", "nickname": "周杰" },
    { "id": "U0088", "nickname": "吴桐" }
  ],
  "graph": { /* GraphData，路径上节点 role="start"/"path_node"/"end"，路径边 is_highlighted=true，meta.path_node_ids 为有序路径 ID */ }
}
```
（若不可达，`reachable: false`, `hop_length: null`, `path_nodes: []`，`graph` 仅包含起点和终点两个节点，绝不抛 500 错误）

#### 4) $N$ 跳邻居查询：`GET /api/query/n-hop`
Query 参数：`user_id`（必填）, `hops=2`（范围 `1..4`）, `limit=250`
响应体：
```json
{
  "graph": { /* GraphData，每个节点包含 hop_distance (0..hops) */ },
  "hop_distribution": { "1": 14, "2": 68 }
}
```

---

### 4.5 异常节点注入、特征提取、检测对比与效果评估 (`/api/anomaly`)

#### 1) 在线人工异常注入：`POST /api/anomaly/inject`
请求体：
```json
{
  "ratio": 0.06,
  "spammer_weight": 0.4,
  "clique_weight": 0.35,
  "random_bot_weight": 0.25,
  "seed": 42
}
```
响应体：
```json
{
  "message": "成功注入 18 个异常节点及 356 条异常关联边",
  "injected_nodes": 18,
  "injected_edges": 356,
  "breakdown": { "spammer": 7, "clique": 6, "random_bot": 5 },
  "total_nodes": 318,
  "total_anomalies": 18
}
```

#### 2) 图结构特征提取：`POST /api/anomaly/extract-features`
计算并将 6 维核心结构特征写回图数据库节点属性（`degree`, `in_degree`, `out_degree`, `in_out_ratio`, `clustering_coef`, `pagerank`, `avg_neighbor_degree`, `reciprocity`）。
响应体：
```json
{
  "message": "图结构特征提取完成",
  "node_count": 318,
  "feature_names": ["degree", "in_out_ratio", "clustering_coef", "pagerank", "avg_neighbor_degree", "reciprocity"],
  "elapsed_ms": 42.3,
  "feature_averages": {
    "normal": { "degree": 8.4, "in_out_ratio": 1.05, "clustering_coef": 0.38, "pagerank": 0.0031, "avg_neighbor_degree": 10.2, "reciprocity": 0.58 },
    "anomaly": { "degree": 34.2, "in_out_ratio": 14.8, "clustering_coef": 0.12, "pagerank": 0.0039, "avg_neighbor_degree": 9.1, "reciprocity": 0.16 }
  }
}
```

#### 3) 多算法异常检测对比与评估：`POST /api/anomaly/detect`
支持的 `methods` 枚举值：
- `"zscore"`：多维统计 Z-Score 离群检测（`category: "statistical"`）
- `"lof"`：局部离群因子 Local Outlier Factor（`category: "statistical"`）
- `"isolation_forest"`：孤立森林 Isolation Forest（`category: "machine_learning"`）
- `"embedding_if"`：谱图拓扑嵌入 + 孤立森林 Spectral Embedding + IF（`category: "machine_learning"`）

请求体：
```json
{
  "methods": ["zscore", "lof", "isolation_forest", "embedding_if"],
  "contamination": 0.06,
  "primary_method": "isolation_forest",
  "top_k": 50,
  "write_back": true
}
```
响应体：
```json
{
  "has_ground_truth": true,
  "total_nodes": 318,
  "ground_truth_anomalies": 18,
  "contamination": 0.06,
  "primary_method": "isolation_forest",
  "feature_names": ["degree", "in_out_ratio", "clustering_coef", "pagerank", "avg_neighbor_degree", "reciprocity"],
  "feature_averages": {
    "normal": { "degree": 8.4, "in_out_ratio": 1.05, "clustering_coef": 0.38, "pagerank": 0.0031, "avg_neighbor_degree": 10.2, "reciprocity": 0.58 },
    "anomaly": { "degree": 34.2, "in_out_ratio": 14.8, "clustering_coef": 0.12, "pagerank": 0.0039, "avg_neighbor_degree": 9.1, "reciprocity": 0.16 }
  },
  "method_results": [
    {
      "method": "zscore",
      "method_label": "多维统计 Z-Score",
      "category": "statistical",
      "predicted_count": 19,
      "precision": 0.7368,
      "recall": 0.7778,
      "f1": 0.7568,
      "auc": 0.8912,
      "runtime_ms": 4.2,
      "tp": 14,
      "fp": 5,
      "fn": 4,
      "per_type_recall": { "spammer": 1.0, "clique": 0.5, "random_bot": 0.8 },
      "predicted_ids": ["U_SPAM_01"]
    }
  ],
  "overlap_summary": {
    "consensus_count": 13,
    "consensus_ids": ["U_SPAM_01"],
    "pairwise_jaccard": {
      "zscore_vs_isolation_forest": 0.6842
    }
  },
  "rankings": [
    {
      "rank": 1,
      "id": "U_SPAM_01",
      "username": "spam_bot_01",
      "nickname": "刷粉推广号01",
      "department": "异常注入组",
      "anomaly_score": 0.9842,
      "predicted_anomaly": 1,
      "is_anomaly": 1,
      "anomaly_type": "spammer",
      "eval_tag": "TP",
      "degree": 92,
      "in_degree": 3,
      "out_degree": 89,
      "in_out_ratio": 22.5,
      "clustering_coef": 0.0084,
      "pagerank": 0.00115,
      "avg_neighbor_degree": 9.4,
      "reciprocity": 0.022,
      "method_scores": {
        "zscore": 0.991,
        "lof": 0.965,
        "isolation_forest": 0.984,
        "embedding_if": 0.979
      }
    }
  ]
}
```
> 注：各算法的 `anomaly_score` 均需归一化映射到 `[0, 1]` 区间（值越大越异常），写入节点的 `anomaly_score` 和 `predicted_anomaly`（以 `primary_method` 为准），方便前端主图谱直接高亮 `predicted_anomaly === 1` 的节点。
