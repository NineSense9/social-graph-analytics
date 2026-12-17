// ============================================================================
// Unified API Contract Types — 100% aligned with docs/api_contract.md v1.0
// ============================================================================

export type AnomalyType = 'normal' | 'spammer' | 'clique' | 'random_bot'

export type NodeRole =
  | 'normal'
  | 'center'
  | 'start'
  | 'end'
  | 'common_friend'
  | 'path_node'
  | 'neighbor'

export interface GraphNode {
  id: string
  username: string
  nickname: string
  department: string
  bio: string
  account_age_days: number
  post_count: number
  is_anomaly: number
  anomaly_type: AnomalyType
  degree: number
  in_degree: number
  out_degree: number
  in_out_ratio: number
  clustering_coef: number
  pagerank: number
  avg_neighbor_degree: number
  reciprocity: number
  anomaly_score: number
  predicted_anomaly: number
  hop_distance?: number
  role?: NodeRole
}

export interface GraphEdge {
  id: string
  source: string
  source_nickname?: string
  target: string
  target_nickname?: string
  relation_type: string
  weight: number
  created_at: string
  is_highlighted?: boolean
}

export interface GraphMeta {
  query_time_ms: number
  total_nodes_in_db: number
  total_edges_in_db: number
  returned_nodes: number
  returned_edges: number
  truncated: boolean
  path_node_ids: string[]
  highlight_node_ids: string[]
  hop_length: number | null
  summary: string
}

export interface GraphData {
  nodes: GraphNode[]
  edges: GraphEdge[]
  meta: GraphMeta
}

// 4.1 System Health & Stats
export interface SystemHealth {
  status: string
  neo4j_connected: boolean
  storage_mode: string
  neo4j_uri: string
  node_count: number
  edge_count: number
  anomaly_count: number
}

export interface DepartmentCount {
  name: string
  count: number
}

export interface AnomalyBreakdown {
  normal: number
  spammer: number
  clique: number
  random_bot: number
  [key: string]: number
}

export interface SystemStats {
  node_count: number
  edge_count: number
  anomaly_count: number
  predicted_anomaly_count: number
  avg_degree: number
  density: number
  departments: DepartmentCount[]
  anomaly_breakdown: AnomalyBreakdown
}

// 4.2 Datasets & Presets
export interface DatasetPreset {
  id: string
  name: string
  description: string
  node_count: number
  edge_count: number
  anomaly_count: number
}

export interface PresetsResponse {
  presets: DatasetPreset[]
}

export interface LoadPresetRequest {
  preset_id: string
  clear_existing: boolean
}

export interface LoadPresetResponse {
  message: string
  preset_id: string
  imported_nodes: number
  imported_edges: number
  anomaly_count: number
  elapsed_ms: number
}

export interface ImportCsvResponse {
  message: string
  imported_nodes: number
  imported_edges: number
  anomaly_count: number
  elapsed_ms: number
}

export interface ClearDatasetResponse {
  message: string
}

// 4.3 Users & Edges CRUD
export type AnomalyFilterType = 'all' | 'gt_anomaly' | 'pred_anomaly' | 'normal'

export interface PaginatedResponse<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export interface NeighborBrief {
  id: string
  nickname: string
  department: string
  is_mutual: boolean
}

export interface UserDetailResponse {
  user: GraphNode
  following: NeighborBrief[]
  followers: NeighborBrief[]
  mutual_count: number
}

export interface CreateUserPayload {
  id: string
  username?: string
  nickname?: string
  department?: string
  bio?: string
  account_age_days?: number
  post_count?: number
  is_anomaly?: number
  anomaly_type?: AnomalyType
}

export interface UpdateUserPayload {
  username?: string
  nickname?: string
  department?: string
  bio?: string
  account_age_days?: number
  post_count?: number
  is_anomaly?: number
  anomaly_type?: AnomalyType
}

export interface CreateEdgePayload {
  source: string
  target: string
  relation_type?: string
  weight?: number
}

// 4.4 Specialized Graph Queries
export type FriendDirection = 'all' | 'outgoing' | 'incoming' | 'mutual'

export interface FriendItem {
  id: string
  nickname: string
  department: string
  direction: FriendDirection | string
  degree: number
}

export interface FriendsQueryResponse {
  graph: GraphData
  friends: FriendItem[]
}

export interface CommonFriendItem {
  id: string
  nickname: string
  department: string
  degree: number
}

export interface CommonFriendsQueryResponse {
  graph: GraphData
  common_friends: CommonFriendItem[]
}

export interface PathNodeBrief {
  id: string
  nickname: string
}

export interface ShortestPathQueryResponse {
  reachable: boolean
  hop_length: number | null
  path_nodes: PathNodeBrief[]
  graph: GraphData
}

export interface NHopQueryResponse {
  graph: GraphData
  hop_distribution: Record<string, number>
}

// 4.5 Anomaly Injection, Feature Extraction, Detection & Evaluation
export type DetectionMethodId = 'zscore' | 'lof' | 'isolation_forest' | 'embedding_if'

export interface InjectAnomalyPayload {
  ratio: number
  spammer_weight: number
  clique_weight: number
  random_bot_weight: number
  seed?: number
}

export interface InjectAnomalyResponse {
  message: string
  injected_nodes: number
  injected_edges: number
  breakdown: {
    spammer: number
    clique: number
    random_bot: number
    [key: string]: number
  }
  total_nodes: number
  total_anomalies: number
}

export interface FeatureVector6D {
  degree: number
  in_out_ratio: number
  clustering_coef: number
  pagerank: number
  avg_neighbor_degree: number
  reciprocity: number
  [key: string]: number
}

export interface FeatureAverages {
  normal: FeatureVector6D
  anomaly: FeatureVector6D
}

export interface ExtractFeaturesResponse {
  message: string
  node_count: number
  feature_names: string[]
  elapsed_ms: number
  feature_averages: FeatureAverages
}

export interface DetectAnomalyPayload {
  methods: DetectionMethodId[]
  contamination: number
  primary_method: DetectionMethodId
  top_k: number
  write_back: boolean
}

export interface MethodEvalResult {
  method: DetectionMethodId
  method_label: string
  category: 'statistical' | 'machine_learning' | string
  predicted_count: number
  precision: number
  recall: number
  f1: number
  auc: number
  runtime_ms: number
  tp: number
  fp: number
  fn: number
  per_type_recall: {
    spammer?: number
    clique?: number
    random_bot?: number
    [key: string]: number | undefined
  }
  predicted_ids: string[]
}

export interface OverlapSummary {
  consensus_count: number
  consensus_ids: string[]
  pairwise_jaccard: Record<string, number>
}

export type EvalTag = 'TP' | 'FP' | 'FN' | 'TN' | string

export interface AnomalyRankingItem {
  rank: number
  id: string
  username: string
  nickname: string
  department: string
  anomaly_score: number
  predicted_anomaly: number
  is_anomaly: number
  anomaly_type: AnomalyType
  eval_tag: EvalTag
  degree: number
  in_degree: number
  out_degree: number
  in_out_ratio: number
  clustering_coef: number
  pagerank: number
  avg_neighbor_degree: number
  reciprocity: number
  method_scores: Partial<Record<DetectionMethodId, number>>
}

export interface DetectAnomalyResponse {
  has_ground_truth: boolean
  total_nodes: number
  ground_truth_anomalies: number
  contamination: number
  primary_method: DetectionMethodId
  feature_names: string[]
  feature_averages: FeatureAverages
  method_results: MethodEvalResult[]
  overlap_summary: OverlapSummary
  rankings: AnomalyRankingItem[]
}
