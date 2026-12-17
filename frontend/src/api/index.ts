import axios, { type AxiosError } from 'axios'
import { ElMessage } from 'element-plus'

export const http = axios.create({
  baseURL: '/api',
  timeout: 45000,
})

http.interceptors.response.use(
  (response) => response,
  (error: AxiosError<{ detail?: string; message?: string }>) => {
    const status = error.response?.status
    const serverDetail =
      error.response?.data?.detail || error.response?.data?.message

    let readableMsg = serverDetail || '请求服务异常，请确认后端 FastAPI 服务 (127.0.0.1:8000) 已启动'
    if (!error.response && error.code === 'ECONNABORTED') {
      readableMsg = '请求超时，图计算或导入耗时较长，请稍后重试'
    } else if (status === 404 && !serverDetail) {
      readableMsg = '请求的资源或节点不存在 (404)'
    } else if (status === 500 && !serverDetail) {
      readableMsg = '服务器内部执行异常 (500)'
    }

    // Allow silent health polling when suppressToast is set
    const config = error.config as (typeof error.config & { suppressToast?: boolean }) | undefined
    if (!config?.suppressToast) {
      ElMessage.error({
        message: readableMsg,
        duration: 3800,
        grouping: true,
      })
    }

    return Promise.reject(new Error(readableMsg))
  }
)

// ============================================================================
// Typed API Endpoints — 100% contract-aligned with docs/api_contract.md
// ============================================================================

import type {
  AnomalyFilterType,
  ClearDatasetResponse,
  CommonFriendsQueryResponse,
  CreateEdgePayload,
  CreateUserPayload,
  DetectAnomalyPayload,
  DetectAnomalyResponse,
  ExtractFeaturesResponse,
  FriendDirection,
  FriendsQueryResponse,
  GraphData,
  GraphEdge,
  GraphNode,
  ImportCsvResponse,
  InjectAnomalyPayload,
  InjectAnomalyResponse,
  LoadPresetRequest,
  LoadPresetResponse,
  NHopQueryResponse,
  PaginatedResponse,
  PresetsResponse,
  ShortestPathQueryResponse,
  SystemHealth,
  SystemStats,
  UpdateUserPayload,
  UserDetailResponse,
} from '@/types/api'

export const systemApi = {
  getHealth(suppressToast = false) {
    return http
      .get<SystemHealth>('/system/health', {
        // @ts-expect-error custom flag handled in interceptor
        suppressToast,
      })
      .then((r) => r.data)
  },
  getStats(suppressToast = false) {
    return http
      .get<SystemStats>('/system/stats', {
        // @ts-expect-error custom flag handled in interceptor
        suppressToast,
      })
      .then((r) => r.data)
  },
}

export const datasetApi = {
  getPresets(suppressToast = false) {
    return http
      .get<PresetsResponse>('/datasets/presets', {
        // @ts-expect-error custom flag handled in interceptor
        suppressToast,
      })
      .then((r) => r.data)
  },
  loadPreset(payload: LoadPresetRequest) {
    return http.post<LoadPresetResponse>('/datasets/load-preset', payload).then((r) => r.data)
  },
  importCsv(formData: FormData) {
    return http
      .post<ImportCsvResponse>('/datasets/import-csv', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      .then((r) => r.data)
  },
  clearDatabase() {
    return http.delete<ClearDatasetResponse>('/datasets/clear').then((r) => r.data)
  },
  exportDataset(format: 'pdf' | 'users_csv' | 'edges_csv' | 'json', datasetName?: string) {
    return http.get<Blob>('/datasets/export', {
      params: { format, ...(datasetName ? { dataset_name: datasetName } : {}) },
      responseType: 'blob',
    })
  },
}

export const reportApi = {
  exportAnomalyPdf(payload: { dataset_name: string; result: DetectAnomalyResponse }) {
    return http.post<Blob>('/reports/anomaly-pdf', payload, {
      responseType: 'blob',
    })
  },
  exportQueryPdf(payload: {
    query_type: 'path' | 'friends' | 'nhop'
    title: string
    subtitle?: string
    dataset_name?: string
    query_time_ms: number
    cypher: string
    data: Record<string, unknown>
  }) {
    return http.post<Blob>('/reports/query-pdf', payload, {
      responseType: 'blob',
    })
  },
  exportUserDossierPdf(userId: string, datasetName?: string) {
    return http.get<Blob>(`/reports/user-pdf/${encodeURIComponent(userId)}`, {
      params: datasetName ? { dataset_name: datasetName } : undefined,
      responseType: 'blob',
    })
  },
}

export const graphApi = {
  getSubgraph(params: {
    limit?: number
    department?: string
    prioritize_anomalies?: boolean
  }) {
    return http.get<GraphData>('/graph/subgraph', { params }).then((r) => r.data)
  },
  getUsers(params: {
    page?: number
    page_size?: number
    keyword?: string
    department?: string
    anomaly_filter?: AnomalyFilterType
  }) {
    return http.get<PaginatedResponse<GraphNode>>('/graph/users', { params }).then((r) => r.data)
  },
  getUserDetail(userId: string) {
    return http
      .get<UserDetailResponse>(`/graph/users/${encodeURIComponent(userId)}`)
      .then((r) => r.data)
  },
  createUser(payload: CreateUserPayload) {
    return http.post<GraphNode>('/graph/users', payload).then((r) => r.data)
  },
  updateUser(userId: string, payload: UpdateUserPayload) {
    return http
      .put<GraphNode>(`/graph/users/${encodeURIComponent(userId)}`, payload)
      .then((r) => r.data)
  },
  deleteUser(userId: string) {
    return http
      .delete<{ message: string; deleted_id: string }>(`/graph/users/${encodeURIComponent(userId)}`)
      .then((r) => r.data)
  },
  getEdges(params: {
    page?: number
    page_size?: number
    source?: string
    target?: string
    keyword?: string
  }) {
    return http.get<PaginatedResponse<GraphEdge>>('/graph/edges', { params }).then((r) => r.data)
  },
  createEdge(payload: CreateEdgePayload) {
    return http.post<GraphEdge>('/graph/edges', payload).then((r) => r.data)
  },
  deleteEdge(params: { source: string; target: string }) {
    return http.delete<{ message: string }>('/graph/edges', { params }).then((r) => r.data)
  },
}

export const queryApi = {
  getFriends(params: { user_id: string; direction?: FriendDirection }) {
    return http.get<FriendsQueryResponse>('/query/friends', { params }).then((r) => r.data)
  },
  getCommonFriends(params: { user_a: string; user_b: string }) {
    return http
      .get<CommonFriendsQueryResponse>('/query/common-friends', { params })
      .then((r) => r.data)
  },
  getShortestPath(params: {
    user_a: string
    user_b: string
    max_hops?: number
    directed?: boolean
  }) {
    return http
      .get<ShortestPathQueryResponse>('/query/shortest-path', { params })
      .then((r) => r.data)
  },
  getNHop(params: { user_id: string; hops?: number; limit?: number }) {
    return http.get<NHopQueryResponse>('/query/n-hop', { params }).then((r) => r.data)
  },
}

export const anomalyApi = {
  inject(payload: InjectAnomalyPayload) {
    return http.post<InjectAnomalyResponse>('/anomaly/inject', payload).then((r) => r.data)
  },
  extractFeatures() {
    return http.post<ExtractFeaturesResponse>('/anomaly/extract-features').then((r) => r.data)
  },
  detect(payload: DetectAnomalyPayload) {
    return http.post<DetectAnomalyResponse>('/anomaly/detect', payload).then((r) => r.data)
  },
}
