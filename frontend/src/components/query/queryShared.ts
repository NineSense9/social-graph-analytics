/**
 * Shared helpers for the 关系查询 page (QueryView + panels).
 * Local to src/components/query — not a global utility.
 */
import type { FriendDirection, GraphNode } from '@/types/api'

export type QueryMode = 'path' | 'friends' | 'nhop'

/** Values a route (or an in-app link) can preload into a panel. */
export interface QueryPreset {
  mode: QueryMode
  a?: string
  b?: string
  directed?: boolean
  direction?: FriendDirection
  hops?: number
  /** Bumped whenever an external navigation should re-prefill + re-run. */
  nonce: number
}

export type QueryParams = Record<string, string>

export const MODE_OPTIONS: Array<{ label: string; value: QueryMode; tourId: string }> = [
  { label: '最短路径', value: 'path', tourId: 'query-tab-path' },
  { label: '好友列表', value: 'friends', tourId: 'query-tab-friends' },
  { label: 'N 跳邻居', value: 'nhop', tourId: 'query-tab-nhop' },
]

export const MAX_PATH_HOPS = 8
export const NHOP_LIMIT = 400

const DIRECTIONS: FriendDirection[] = ['all', 'outgoing', 'incoming', 'mutual']

function first(v: unknown): string | undefined {
  if (Array.isArray(v)) return first(v[0])
  return typeof v === 'string' && v.trim() ? v.trim() : undefined
}

export function parseMode(v: unknown): QueryMode {
  const s = first(v)
  return s === 'friends' || s === 'nhop' || s === 'path' ? s : 'path'
}

/** Route query → preset (the panel decides whether it applies). */
export function presetFromQuery(q: Record<string, unknown>, nonce: number): QueryPreset {
  const mode = parseMode(q.mode)
  const dirRaw = first(q.direction)
  const hopsRaw = Number(first(q.hops))
  return {
    mode,
    a: first(q.a),
    b: first(q.b),
    directed: first(q.dir) === '1' || first(q.directed) === 'true',
    direction: DIRECTIONS.includes(dirRaw as FriendDirection) ? (dirRaw as FriendDirection) : undefined,
    hops: Number.isFinite(hopsRaw) && hopsRaw >= 1 && hopsRaw <= 4 ? Math.round(hopsRaw) : undefined,
    nonce,
  }
}

/** Stable comparison key for a route query object. */
export function queryKey(q: Record<string, unknown>): string {
  return Object.keys(q)
    .filter((k) => first(q[k]) !== undefined)
    .sort()
    .map((k) => `${k}=${first(q[k])}`)
    .join('&')
}

function isNormal(u: GraphNode): boolean {
  return !u.is_anomaly && (u.anomaly_type ?? 'normal') === 'normal'
}

function byDegree(users: GraphNode[]): GraphNode[] {
  return [...users].sort((x, y) => (y.degree ?? 0) - (x.degree ?? 0) || x.id.localeCompare(y.id))
}

/** Two well-connected real users from different departments. */
export function pickDefaultPair(users: GraphNode[]): [string, string] | null {
  const pool = byDegree(users.filter(isNormal))
  const list = pool.length >= 2 ? pool : byDegree(users)
  if (list.length < 2) return null
  const a = list[0]
  const b = list.find((u) => u.id !== a.id && u.department !== a.department) ?? list[1]
  return [a.id, b.id]
}

export function pickDefaultUser(users: GraphNode[]): string | null {
  const pool = byDegree(users.filter(isNormal))
  return (pool[0] ?? byDegree(users)[0])?.id ?? null
}

export function displayName(n: { nickname?: string; id: string } | undefined | null, fallback = ''): string {
  if (!n) return fallback
  return n.nickname || n.id
}

/* ------------------------------------------------------------------------ */
/* Cypher equivalents (shown in the collapsible code block)                  */
/* ------------------------------------------------------------------------ */

export function cypherShortestPath(a: string, b: string, directed: boolean, maxHops = MAX_PATH_HOPS): string {
  const rel = directed ? `-[:FOLLOWS*..${maxHops}]->` : `-[:FOLLOWS*..${maxHops}]-`
  return [
    `// $a = "${a}", $b = "${b}"`,
    'MATCH (a:User {id: $a}), (b:User {id: $b})',
    `MATCH p = shortestPath((a)${rel}(b))`,
    'RETURN p, length(p) AS hops',
  ].join('\n')
}

export function cypherFriends(uid: string, direction: FriendDirection): string {
  const where: Record<FriendDirection, string> = {
    all: '',
    outgoing: 'WHERE is_out',
    incoming: 'WHERE is_in',
    mutual: 'WHERE is_out AND is_in',
  }
  return [
    `// $uid = "${uid}"`,
    'MATCH (u:User {id: $uid})-[:FOLLOWS]-(f:User)',
    'WITH DISTINCT u, f',
    'WITH f,',
    '     EXISTS { (u)-[:FOLLOWS]->(f) } AS is_out,',
    '     EXISTS { (f)-[:FOLLOWS]->(u) } AS is_in',
    ...(where[direction] ? [where[direction]] : []),
    'RETURN f, is_out AND is_in AS mutual',
    'ORDER BY f.degree DESC',
  ].join('\n')
}

export function cypherNHop(uid: string, hops: number): string {
  return [
    `// $uid = "${uid}"`,
    'MATCH (c:User {id: $uid}), (n:User)',
    'WHERE n.id <> c.id',
    `MATCH p = shortestPath((c)-[:FOLLOWS*..${hops}]-(n))`,
    'RETURN n, length(p) AS hop',
    'ORDER BY hop, n.degree DESC',
  ].join('\n')
}
