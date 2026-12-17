import { ref } from 'vue'

export type TourPlacement = 'top' | 'right' | 'bottom' | 'left'

export interface TourChapter {
  id: string
  label: string
  route: string
}

export interface TourStep {
  id: string
  chapterId: string
  pageLabel: string
  route: string
  selector: string
  title: string
  description: string
  placement: TourPlacement
  /** Optional selector to click before locating target (e.g., switch tabs cleanly on forward & backward navigation). */
  clickBefore?: string
  /** Optional Home full-viewport slide index (0..4) so HomeView smoothly glides to the right slide first. */
  homeSlide?: number
  /** Extra padding around the spotlight cutout (px). */
  padding?: number
  /** Skip this step on narrow mobile viewports (<= 960px) where the element is hidden. */
  skipOnNarrow?: boolean
}

export const TOUR_CHAPTERS: TourChapter[] = [
  { id: 'home', label: '总览', route: '/' },
  { id: 'circle', label: '社交圈', route: '/circle' },
  { id: 'query', label: '关系查询', route: '/query' },
  { id: 'anomaly', label: '异常检测', route: '/anomaly' },
  { id: 'data', label: '数据管理', route: '/data' },
]

export const TOUR_STEPS: TourStep[] = [
  // ---------- 总览 (7 steps) ----------
  {
    id: 'nav-dataset',
    chapterId: 'home',
    pageLabel: '全局导航',
    route: '/',
    selector: '[data-tour="nav-dataset"]',
    homeSlide: 0,
    title: '图数据库状态与数据集切换',
    description: '绿点指示当前 Neo4j 连接状态；点击胶囊可在校园社交网络、纯净基线与 Facebook 真实数据集之间随时切换。',
    placement: 'bottom',
    padding: 8,
  },
  {
    id: 'home-telemetry',
    chapterId: 'home',
    pageLabel: '总览 · 全景星图',
    route: '/',
    selector: '[data-tour="home-telemetry"]',
    homeSlide: 0,
    title: '全网规模与异常概览',
    description: '汇总当前社交网络中的账号总数、关注连接量与潜伏异常数；下方按钮可直接跳转至异常检测或个人社交圈。',
    placement: 'right',
    padding: 12,
  },
  {
    id: 'home-radar',
    chapterId: 'home',
    pageLabel: '总览 · 全景星图',
    route: '/',
    selector: '[data-tour="home-radar"]',
    homeSlide: 0,
    title: '异常类型聚光雷达',
    description: '点击任意异常类别即可在右侧三维星图中聚焦该类账号及其跨院系渗透路径；悬停节点可查看详情，点击节点进入其社交圈。',
    placement: 'top',
    padding: 8,
    skipOnNarrow: true,
  },
  {
    id: 'home-fingerprints',
    chapterId: 'home',
    pageLabel: '总览 · 异常指纹',
    route: '/',
    selector: '[data-tour="home-fingerprints"]',
    homeSlide: 1,
    title: '三类异常拓扑指纹',
    description: '直观拆解刷粉营销号、水军互关团伙与跨社群机器号的典型连接形状；点击任意卡片可下钻查看代表样本的社交圈。',
    placement: 'top',
    padding: 10,
  },
  {
    id: 'home-chord',
    chapterId: 'home',
    pageLabel: '总览 · 社群脉络',
    route: '/',
    selector: '[data-tour="home-chord"]',
    homeSlide: 2,
    title: '院系跨圈关系弦图',
    description: '默认展示纯净院系间的渐变关注往来，悬停弧段或右侧排行可追踪对应流向，也可一键切换叠加异常跨院渗透视图。',
    placement: 'right',
    padding: 10,
  },
  {
    id: 'home-scatter',
    chapterId: 'home',
    pageLabel: '总览 · 分布象限',
    route: '/',
    selector: '[data-tour="home-scatter"]',
    homeSlide: 3,
    title: '连接数与聚类二维象限',
    description: '按度数与聚类系数映射每个账号的位置；悬停右侧象限卡片可在散点图中同步高亮对应人群并对比中位基准。',
    placement: 'bottom',
    padding: 10,
  },
  {
    id: 'home-algo',
    chapterId: 'home',
    pageLabel: '总览 · 算法答卷',
    route: '/',
    selector: '[data-tour="home-algo"]',
    homeSlide: 4,
    title: '四种检测算法表现总览',
    description: '同场对比统计基线与图谱嵌入模型的 F1、精确率、召回率及分类型检出率，并支持直接导出 PDF 检测报告或进入检测工作台。',
    placement: 'top',
    padding: 10,
  },

  // ---------- 社交圈 (4 steps) ----------
  {
    id: 'circle-picker',
    chapterId: 'circle',
    pageLabel: '社交圈',
    route: '/circle',
    clickBefore: '[data-tour="circle-tab-ego"]',
    selector: '[data-tour="circle-picker"]',
    title: '检索中心用户与模式切换',
    description: '按姓名、用户名或学号快速定位任意账号作为中心人物，右侧可在「个人社交圈」与「共同好友」两种分析模式间切换。',
    placement: 'bottom',
    padding: 8,
  },
  {
    id: 'circle-ego',
    chapterId: 'circle',
    pageLabel: '社交圈 · 个人视图',
    route: '/circle',
    clickBefore: '[data-tour="circle-tab-ego"]',
    selector: '[data-tour="circle-ego"]',
    title: '两层同心圆社交雷达',
    description: '内圈为直接好友、外圈为二度好友；左上角可按互关或关联异常筛选，点击外圈院系弧段可定向聚焦，点击任意节点即以其为中心重排。',
    placement: 'right',
    padding: 8,
  },
  {
    id: 'circle-dossier',
    chapterId: 'circle',
    pageLabel: '社交圈 · 个人档案',
    route: '/circle',
    clickBefore: '[data-tour="circle-tab-ego"]',
    selector: '[data-tour="circle-dossier"]',
    title: '个人档案与 6 维结构体检',
    description: '将当前用户的 6 项图结构指标与 80% 正常用户分位区间对照，超出常态的指标会以红色标出，下方可一键追查最短路径或共同好友。',
    placement: 'left',
    padding: 8,
  },
  {
    id: 'circle-common',
    chapterId: 'circle',
    pageLabel: '社交圈 · 共同好友',
    route: '/circle',
    clickBefore: '[data-tour="circle-tab-common"]',
    selector: '[data-tour="circle-common"]',
    title: '双人共同好友透视',
    description: '在顶部选择 A、B 两位用户并点击查询，系统将在 Neo4j 中检索两人的交集好友；悬停中间胶囊可点亮双侧连接曲线。',
    placement: 'bottom',
    padding: 10,
  },

  // ---------- 关系查询 (3 steps) ----------
  {
    id: 'query-path',
    chapterId: 'query',
    pageLabel: '关系查询 · 最短路径',
    route: '/query',
    clickBefore: '[data-tour="query-tab-path"]',
    selector: '[data-tour="query-path"]',
    title: '最短路径检索与 Cypher 查看',
    description: '查询两人之间的最短关注链条，支持有向与无向切换；结果区实时显示 Neo4j 查询耗时，并可展开实际 Cypher 语句或导出 PDF 报告。',
    placement: 'bottom',
    padding: 10,
  },
  {
    id: 'query-friends',
    chapterId: 'query',
    pageLabel: '关系查询 · 好友列表',
    route: '/query',
    clickBefore: '[data-tour="query-tab-friends"]',
    selector: '[data-tour="query-friends"]',
    title: '好友列表按院系归类',
    description: '按全部、单向关注、粉丝或互关维度筛选指定用户的直接关系，自动按院系分组展示，点击任意成员可进入其社交圈。',
    placement: 'bottom',
    padding: 10,
  },
  {
    id: 'query-nhop',
    chapterId: 'query',
    pageLabel: '关系查询 · N 跳邻居',
    route: '/query',
    clickBefore: '[data-tour="query-tab-nhop"]',
    selector: '[data-tour="query-nhop"]',
    title: 'N 跳扩散触达瀑布图',
    description: '统计从指定用户出发 1 至 4 跳内触达的新增人数与累计全网覆盖率，按院系配色分段展示社交扩散范围。',
    placement: 'bottom',
    padding: 10,
  },

  // ---------- 异常检测 (3 steps) ----------
  {
    id: 'anomaly-control',
    chapterId: 'anomaly',
    pageLabel: '异常检测 · 参数与注入',
    route: '/anomaly',
    selector: '[data-tour="anomaly-control"]',
    title: '检测参数配置与在线异常注入',
    description: '可调整预计异常占比与排行主算法；点击「注入异常账号」可在当前图谱中动态合成刷粉、水军或机器号，随后点击「运行检测」重新评估。',
    placement: 'bottom',
    padding: 10,
  },
  {
    id: 'anomaly-charts',
    chapterId: 'anomaly',
    pageLabel: '异常检测 · 评估图表',
    route: '/anomaly',
    selector: '[data-tour="anomaly-charts"]',
    title: '多维评估图表与报告导出',
    description: '涵盖指标柱状图、分类型召回率、6 维特征雷达、得分阈值分离曲线、算法一致性热力图与耗时权衡图；顶部支持导出 PDF 分析报告、CSV 榜单与 Markdown 摘要。',
    placement: 'top',
    padding: 10,
  },
  {
    id: 'anomaly-ranking',
    chapterId: 'anomaly',
    pageLabel: '异常检测 · 得分排行',
    route: '/anomaly',
    selector: '[data-tour="anomaly-ranking"]',
    title: '异常得分榜单与下钻定位',
    description: '按主算法得分降序展示可疑账号及四算法对照分值，支持按命中、误报、漏报筛选并导出排行 CSV；点击任意行可直达该账号社交圈。',
    placement: 'top',
    padding: 10,
  },

  // ---------- 数据管理 (3 steps) ----------
  {
    id: 'data-presets',
    chapterId: 'data',
    pageLabel: '数据管理 · 预置数据',
    route: '/data',
    selector: '[data-tour="data-presets"]',
    title: '预置图数据集一键切换',
    description: '内置含异常校园网、纯净校园基线及 Stanford Facebook 真实网络三套数据，点击即可替换图数据库并自动重算全图拓扑特征。',
    placement: 'bottom',
    padding: 10,
  },
  {
    id: 'data-import-export',
    chapterId: 'data',
    pageLabel: '数据管理 · 导入导出',
    route: '/data',
    selector: '[data-tour="data-import-export"]',
    title: 'CSV 批量导入与全图导出',
    description: '支持拖拽上传自定义关系表与用户表（附标准 CSV 模板），下方可直接从 Neo4j 导出图谱分析报告 PDF，以及全量用户 CSV 与关系 CSV。',
    placement: 'top',
    padding: 10,
  },
  {
    id: 'data-records',
    chapterId: 'data',
    pageLabel: '数据管理 · 记录维护',
    route: '/data',
    clickBefore: '[data-tour="data-tab-users"]',
    selector: '[data-tour="data-records"]',
    title: '用户与关注关系在线维护',
    description: '支持按关键词、院系与异常标签筛选用户并在线新增、编辑或删除节点；切换至「关系」标签页可浏览和增删关注边。',
    placement: 'top',
    padding: 10,
  },
]

const isOpen = ref(false)
const startRoute = ref<string | null>(null)

export function useTourStore() {
  function openTour(currentPath?: string) {
    startRoute.value = currentPath ?? null
    isOpen.value = true
  }
  function closeTour() {
    isOpen.value = false
  }
  return {
    isOpen,
    startRoute,
    openTour,
    closeTour,
  }
}
