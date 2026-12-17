/**
 * Unified export helpers for CSV (UTF-8 BOM for Excel), JSON, and thesis-ready Markdown reports.
 */
import { ElMessage } from 'element-plus'
import { datasetApi } from '@/api'
import { downloadTextFile } from '@/utils/formatters'
import { ANOMALY_TYPES, type AnomalyTypeKey } from '@/utils/palette'
import { FEATURE_META, METHOD_BY_ID } from '@/components/anomaly/anomalyMeta'
import type { DetectAnomalyResponse } from '@/types/api'

function csvEscape(val: unknown): string {
  const s = val == null ? '' : String(val)
  return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s
}

export function buildCsv(headers: string[], rows: Array<Array<unknown>>): string {
  const head = headers.map(csvEscape).join(',')
  const body = rows.map((r) => r.map(csvEscape).join(',')).join('\r\n')
  return `${head}\r\n${body}\r\n`
}

function dateStamp(): string {
  return new Date().toISOString().slice(0, 10)
}

/** Trigger browser download of a server-exported full graph file (users CSV / edges CSV / JSON). */
export async function downloadServerGraph(format: 'users_csv' | 'edges_csv' | 'json'): Promise<void> {
  const resp = await datasetApi.exportDataset(format)
  const blob = resp.data
  const cd = String(resp.headers['content-disposition'] || '')
  const match = cd.match(/filename="?([^"]+)"?/)
  const fallback =
    format === 'users_csv'
      ? `social_graph_users_${dateStamp()}.csv`
      : format === 'edges_csv'
        ? `social_graph_edges_${dateStamp()}.csv`
        : `social_graph_full_${dateStamp()}.json`
  const filename = match?.[1] || fallback
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
  ElMessage.success(`已导出 ${filename}`)
}

export function exportAnomalyRankingsCsv(result: DetectAnomalyResponse): void {
  const headers = [
    '排名',
    '用户ID',
    '昵称',
    '院系',
    '主算法得分',
    '模型预测',
    '真实标签',
    '异常类型',
    '评估标记',
    '连接数',
    '出度',
    '入度',
    '聚类系数',
    'PageRank',
    '互关比例',
    'Z-Score得分',
    'LOF得分',
    'IsolationForest得分',
    '谱图嵌入+IF得分',
  ]
  const rows = result.rankings.map((r) => [
    r.rank,
    r.id,
    r.nickname || r.username || r.id,
    r.department,
    r.anomaly_score.toFixed(4),
    r.predicted_anomaly ? '异常' : '正常',
    r.is_anomaly ? '异常' : '正常',
    r.anomaly_type in ANOMALY_TYPES ? ANOMALY_TYPES[r.anomaly_type as AnomalyTypeKey].label : '正常',
    r.eval_tag,
    r.degree,
    r.out_degree,
    r.in_degree,
    r.clustering_coef.toFixed(4),
    r.pagerank.toFixed(6),
    r.reciprocity.toFixed(4),
    r.method_scores?.zscore?.toFixed(4) ?? '',
    r.method_scores?.lof?.toFixed(4) ?? '',
    r.method_scores?.isolation_forest?.toFixed(4) ?? '',
    r.method_scores?.embedding_if?.toFixed(4) ?? '',
  ])
  const filename = `anomaly_rankings_${dateStamp()}.csv`
  downloadTextFile(filename, buildCsv(headers, rows), 'text/csv;charset=utf-8;')
  ElMessage.success(`已导出 ${filename}`)
}

export function exportAnomalyReportJson(result: DetectAnomalyResponse, datasetName: string): void {
  const filename = `anomaly_report_${dateStamp()}.json`
  const payload = {
    dataset: datasetName,
    exported_at: new Date().toISOString(),
    ...result,
  }
  downloadTextFile(filename, JSON.stringify(payload, null, 2), 'application/json;charset=utf-8;')
  ElMessage.success(`已导出 ${filename}`)
}

export function exportAnomalyReportMarkdown(result: DetectAnomalyResponse, datasetName: string): void {
  const lines: string[] = []
  lines.push(`# 社交网络异常检测评估报告`)
  lines.push('')
  lines.push(`- **数据集**：${datasetName}`)
  lines.push(`- **节点总数**：${result.total_nodes}`)
  lines.push(`- **真实异常数**：${result.has_ground_truth ? result.ground_truth_anomalies : '无真实标注'}`)
  lines.push(`- **设定异常比例**：${(result.contamination * 100).toFixed(1)}%`)
  lines.push(`- **四算法共识锁定**：${result.overlap_summary?.consensus_count ?? 0} 个高置信度节点`)
  lines.push('')
  lines.push('## 一、四种算法评估指标对比')
  lines.push('')
  lines.push('| 算法 | 类别 | Precision | Recall | F1 | ROC-AUC | TP | FP | FN | 耗时 (ms) |')
  lines.push('| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |')
  for (const m of result.method_results) {
    const meta = METHOD_BY_ID[m.method]
    lines.push(
      `| ${meta?.name ?? m.method} | ${meta?.categoryLabel ?? m.category} | ${m.precision.toFixed(4)} | ${m.recall.toFixed(4)} | ${m.f1.toFixed(4)} | ${m.auc.toFixed(4)} | ${m.tp} | ${m.fp} | ${m.fn} | ${m.runtime_ms.toFixed(1)} |`,
    )
  }

  if (result.has_ground_truth) {
    lines.push('')
    lines.push('## 二、分类型异常检出率 (Per-Type Recall)')
    lines.push('')
    lines.push('| 算法 | 刷粉营销号 | 水军互关团伙 | 跨社群机器号 |')
    lines.push('| --- | ---: | ---: | ---: |')
    for (const m of result.method_results) {
      const meta = METHOD_BY_ID[m.method]
      const p = (v: number | undefined) => (v == null ? '—' : `${Math.round(v * 100)}%`)
      lines.push(
        `| ${meta?.name ?? m.method} | ${p(m.per_type_recall?.spammer)} | ${p(m.per_type_recall?.clique)} | ${p(m.per_type_recall?.random_bot)} |`,
      )
    }
  }

  if (result.feature_averages) {
    lines.push('')
    lines.push('## 三、6 维拓扑特征均值对比（正常 vs 异常）')
    lines.push('')
    lines.push('| 特征 | 正常用户均值 | 异常账号均值 |')
    lines.push('| --- | ---: | ---: |')
    for (const key of Object.keys(FEATURE_META)) {
      const nVal = result.feature_averages.normal?.[key]
      const aVal = result.feature_averages.anomaly?.[key]
      if (nVal == null || aVal == null) continue
      lines.push(`| ${FEATURE_META[key].label} | ${Number(nVal).toFixed(4)} | ${Number(aVal).toFixed(4)} |`)
    }
  }

  lines.push('')
  lines.push('## 四、Top-20 异常得分榜单')
  lines.push('')
  lines.push('| 排名 | ID | 昵称 | 院系 | 得分 | 真实类型 | 判定 |')
  lines.push('| ---: | --- | --- | --- | ---: | --- | --- |')
  for (const r of result.rankings.slice(0, 20)) {
    const tLabel =
      r.is_anomaly && r.anomaly_type in ANOMALY_TYPES
        ? ANOMALY_TYPES[r.anomaly_type as AnomalyTypeKey].short
        : '正常'
    lines.push(`| ${r.rank} | ${r.id} | ${r.nickname} | ${r.department} | ${r.anomaly_score.toFixed(3)} | ${tLabel} | ${r.eval_tag} |`)
  }

  const filename = `anomaly_thesis_report_${dateStamp()}.md`
  downloadTextFile(filename, lines.join('\n'), 'text/markdown;charset=utf-8;')
  ElMessage.success(`已导出 ${filename}`)
}

export function exportQueryJson(prefix: string, payload: unknown): void {
  const filename = `${prefix}_${dateStamp()}.json`
  downloadTextFile(filename, JSON.stringify(payload, null, 2), 'application/json;charset=utf-8;')
  ElMessage.success(`已导出 ${filename}`)
}
