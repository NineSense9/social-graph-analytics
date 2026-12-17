/**
 * Plain-language copy and identity composition for the preset datasets.
 * Group counts are read from data/presets/<id>/users.csv (normal accounts only),
 * so the department strip on each tile is drawn to true proportions.
 */
export interface PresetMeta {
  title: string
  text: string
  groupLabel: string
  groups: Array<{ name: string; count: number }>
}

export const PRESET_META: Record<string, PresetMeta> = {
  campus_social: {
    title: '校园社交网络',
    text: '一所大学六个院系的同学关系，里面混进了刷粉号、水军团伙和机器号。打开就能直接演示检测。',
    groupLabel: '6 个院系',
    groups: [
      { name: '计算机学院', count: 56 },
      { name: '人工智能学院', count: 52 },
      { name: '电子信息学院', count: 50 },
      { name: '数学与统计学院', count: 48 },
      { name: '经济管理学院', count: 48 },
      { name: '数字媒体学院', count: 46 },
    ],
  },
  campus_social_clean: {
    title: '校园社交网络（干净版）',
    text: '同一所学校，但没有任何假账号。适合在现场注入异常，再看算法能不能把它们找出来。',
    groupLabel: '6 个院系',
    groups: [
      { name: '计算机学院', count: 56 },
      { name: '人工智能学院', count: 52 },
      { name: '电子信息学院', count: 50 },
      { name: '数学与统计学院', count: 48 },
      { name: '经济管理学院', count: 48 },
      { name: '数字媒体学院', count: 46 },
    ],
  },
  snap_facebook: {
    title: 'Facebook 真实社交网络',
    text: '取自斯坦福 SNAP 公开的 Facebook 好友关系，规模更大。适合比较算法效果和测试多跳查询的速度。',
    groupLabel: '8 个兴趣社群',
    groups: [
      { name: '社群A·理工校友圈', count: 136 },
      { name: '社群B·开源技术圈', count: 104 },
      { name: '社群C·学术科研圈', count: 173 },
      { name: '社群D·数字创意圈', count: 108 },
      { name: '社群E·金融创投圈', count: 119 },
      { name: '社群F·户外运动圈', count: 124 },
      { name: '社群G·音乐影像圈', count: 94 },
      { name: '社群H·游戏电竞圈', count: 142 },
    ],
  },
}

const USERS_TEMPLATE = [
  'id,username,nickname,department,bio,account_age_days,post_count,is_anomaly,anomaly_type',
  'U0001,lin_yu,林宇,计算机学院,图计算爱好者,620,85,0,normal',
  'U0002,chen_chen,陈晨,人工智能学院,喜欢拍照和跑步,410,42,0,normal',
  'U0003,promo_helper,校园福利助手,数学与统计学院,每日福利 私信领取,12,380,1,spammer',
].join('\n')

const EDGES_TEMPLATE = [
  'source,target,relation_type,weight,created_at',
  'U0001,U0002,FRIEND,1.5,2026-02-10',
  'U0002,U0001,FRIEND,1.5,2026-02-10',
  'U0003,U0001,FOLLOWS,1.0,2026-03-01',
].join('\n')

export const CSV_TEMPLATES = {
  users: { filename: 'users_template.csv', content: USERS_TEMPLATE + '\n' },
  edges: { filename: 'edges_template.csv', content: EDGES_TEMPLATE + '\n' },
}

export const RELATION_LABELS: Record<string, string> = {
  FOLLOWS: '关注',
  FRIEND: '好友',
}

export function relationLabel(type?: string): string {
  if (!type) return '关注'
  return RELATION_LABELS[type.toUpperCase()] ?? type
}
