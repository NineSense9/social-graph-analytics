from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field

NodeRole = Literal[
    "normal",
    "center",
    "start",
    "end",
    "common_friend",
    "path_node",
    "neighbor",
]

AnomalyMethod = Literal[
    "zscore",
    "lof",
    "isolation_forest",
    "embedding_if",
]


# ============================================================
# 3. 通用图谱数据结构 GraphData
# ============================================================
class GraphNode(BaseModel):
    id: str
    username: str
    nickname: str
    department: str = "未分组"
    bio: str = ""
    account_age_days: int = 365
    post_count: int = 20
    is_anomaly: int = 0
    anomaly_type: str = "normal"
    degree: int = 0
    in_degree: int = 0
    out_degree: int = 0
    in_out_ratio: float = 0.0
    clustering_coef: float = 0.0
    pagerank: float = 0.0
    avg_neighbor_degree: float = 0.0
    reciprocity: float = 0.0
    anomaly_score: float = 0.0
    predicted_anomaly: int = 0
    hop_distance: int = 0
    role: NodeRole = "normal"


class GraphEdge(BaseModel):
    id: str
    source: str
    target: str
    relation_type: str = "FOLLOWS"
    weight: float = 1.0
    created_at: str = "2026-01-01"
    is_highlighted: bool = False


class GraphMeta(BaseModel):
    query_time_ms: float
    total_nodes_in_db: int
    total_edges_in_db: int
    returned_nodes: int
    returned_edges: int
    truncated: bool = False
    path_node_ids: list[str] = Field(default_factory=list)
    highlight_node_ids: list[str] = Field(default_factory=list)
    hop_length: Optional[int] = None
    summary: str = ""


class GraphData(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    meta: GraphMeta


# ============================================================
# 4.1 系统状态与概览 (/api/system)
# ============================================================
class SystemHealthResponse(BaseModel):
    status: str = "ok"
    neo4j_connected: bool
    storage_mode: Literal["neo4j", "memory_fallback"]
    neo4j_uri: str
    node_count: int
    edge_count: int
    anomaly_count: int


class DepartmentStat(BaseModel):
    name: str
    count: int


class AnomalyBreakdown(BaseModel):
    normal: int = 0
    spammer: int = 0
    clique: int = 0
    random_bot: int = 0


class SystemStatsResponse(BaseModel):
    node_count: int
    edge_count: int
    anomaly_count: int
    predicted_anomaly_count: int
    avg_degree: float
    density: float
    departments: list[DepartmentStat]
    anomaly_breakdown: AnomalyBreakdown


# ============================================================
# 4.2 数据导入与预置数据集管理 (/api/datasets)
# ============================================================
class PresetInfo(BaseModel):
    id: str
    name: str
    description: str
    node_count: int
    edge_count: int
    anomaly_count: int


class PresetsListResponse(BaseModel):
    presets: list[PresetInfo]


class LoadPresetRequest(BaseModel):
    preset_id: str
    clear_existing: bool = True


class LoadPresetResponse(BaseModel):
    message: str
    preset_id: str
    imported_nodes: int
    imported_edges: int
    anomaly_count: int
    elapsed_ms: float


class ImportCsvResponse(BaseModel):
    message: str
    imported_nodes: int
    imported_edges: int
    anomaly_count: int
    elapsed_ms: float


class SimpleMessageResponse(BaseModel):
    message: str


# ============================================================
# 4.3 用户节点与关系 CRUD (/api/graph)
# ============================================================
class PaginatedUsersResponse(BaseModel):
    items: list[GraphNode]
    total: int
    page: int
    page_size: int


class UserRelationBrief(BaseModel):
    id: str
    nickname: str
    department: str
    is_mutual: bool


class UserDetailResponse(BaseModel):
    user: GraphNode
    following: list[UserRelationBrief]
    followers: list[UserRelationBrief]
    mutual_count: int


class UserCreateRequest(BaseModel):
    id: str = Field(..., min_length=1)
    username: Optional[str] = None
    nickname: Optional[str] = None
    department: str = "未分组"
    bio: str = ""
    account_age_days: int = Field(default=365, ge=0)
    post_count: int = Field(default=20, ge=0)
    is_anomaly: int = Field(default=0, ge=0, le=1)
    anomaly_type: str = "normal"


class UserUpdateRequest(BaseModel):
    username: Optional[str] = None
    nickname: Optional[str] = None
    department: Optional[str] = None
    bio: Optional[str] = None
    account_age_days: Optional[int] = Field(default=None, ge=0)
    post_count: Optional[int] = Field(default=None, ge=0)
    is_anomaly: Optional[int] = Field(default=None, ge=0, le=1)
    anomaly_type: Optional[str] = None


class UserDeleteResponse(BaseModel):
    message: str
    deleted_id: str


class EdgeListItem(BaseModel):
    id: str
    source: str
    source_nickname: str
    target: str
    target_nickname: str
    relation_type: str = "FOLLOWS"
    weight: float = 1.0
    created_at: str = "2026-01-01"
    is_highlighted: bool = False


class PaginatedEdgesResponse(BaseModel):
    items: list[EdgeListItem]
    total: int
    page: int
    page_size: int


class EdgeCreateRequest(BaseModel):
    source: str = Field(..., min_length=1)
    target: str = Field(..., min_length=1)
    relation_type: str = "FOLLOWS"
    weight: float = Field(default=1.0, gt=0.0)
    created_at: Optional[str] = None


# ============================================================
# 4.4 四类社交图关系专项查询 (/api/query)
# ============================================================
class FriendItem(BaseModel):
    id: str
    nickname: str
    department: str
    direction: Literal["outgoing", "incoming", "mutual"]
    degree: int


class FriendsQueryResponse(BaseModel):
    graph: GraphData
    friends: list[FriendItem]


class CommonFriendItem(BaseModel):
    id: str
    nickname: str
    department: str
    degree: int


class CommonFriendsQueryResponse(BaseModel):
    graph: GraphData
    common_friends: list[CommonFriendItem]


class PathNodeBrief(BaseModel):
    id: str
    nickname: str


class ShortestPathQueryResponse(BaseModel):
    reachable: bool
    hop_length: Optional[int] = None
    path_nodes: list[PathNodeBrief]
    graph: GraphData


class NHopQueryResponse(BaseModel):
    graph: GraphData
    hop_distribution: dict[str, int]


# ============================================================
# 4.5 异常节点注入、特征提取、检测对比与效果评估 (/api/anomaly)
# ============================================================
class AnomalyInjectRequest(BaseModel):
    ratio: float = Field(default=0.06, gt=0.0, le=0.5)
    spammer_weight: float = Field(default=0.4, ge=0.0)
    clique_weight: float = Field(default=0.35, ge=0.0)
    random_bot_weight: float = Field(default=0.25, ge=0.0)
    seed: int = 42


class InjectBreakdown(BaseModel):
    spammer: int = 0
    clique: int = 0
    random_bot: int = 0


class AnomalyInjectResponse(BaseModel):
    message: str
    injected_nodes: int
    injected_edges: int
    breakdown: InjectBreakdown
    total_nodes: int
    total_anomalies: int


class ExtractFeaturesResponse(BaseModel):
    message: str
    node_count: int
    feature_names: list[str]
    elapsed_ms: float
    feature_averages: dict[str, dict[str, float]]


class AnomalyDetectRequest(BaseModel):
    methods: list[AnomalyMethod] = Field(
        default_factory=lambda: ["zscore", "lof", "isolation_forest", "embedding_if"],
        min_length=1,
    )
    contamination: float = Field(default=0.06, gt=0.0, le=0.45)
    primary_method: AnomalyMethod = "isolation_forest"
    top_k: int = Field(default=50, ge=1, le=1000)
    write_back: bool = True


class MethodEvalResult(BaseModel):
    method: str
    method_label: str
    category: Literal["statistical", "machine_learning"]
    predicted_count: int
    precision: Optional[float] = None
    recall: Optional[float] = None
    f1: Optional[float] = None
    auc: Optional[float] = None
    runtime_ms: float
    tp: Optional[int] = None
    fp: Optional[int] = None
    fn: Optional[int] = None
    per_type_recall: Optional[dict[str, Optional[float]]] = None
    predicted_ids: list[str] = Field(default_factory=list)


class OverlapSummary(BaseModel):
    consensus_count: int
    consensus_ids: list[str]
    pairwise_jaccard: dict[str, float]


class AnomalyRankingItem(BaseModel):
    rank: int
    id: str
    username: str
    nickname: str
    department: str
    anomaly_score: float
    predicted_anomaly: int
    is_anomaly: int
    anomaly_type: str
    eval_tag: str
    degree: int
    in_degree: int
    out_degree: int
    in_out_ratio: float
    clustering_coef: float
    pagerank: float
    avg_neighbor_degree: float
    reciprocity: float
    method_scores: dict[str, float]


class AnomalyDetectResponse(BaseModel):
    has_ground_truth: bool
    total_nodes: int
    ground_truth_anomalies: int
    contamination: float
    primary_method: str
    feature_names: list[str]
    feature_averages: dict[str, dict[str, float]]
    method_results: list[MethodEvalResult]
    overlap_summary: OverlapSummary
    rankings: list[AnomalyRankingItem]
