// ============================================================
// 在线监测 — 部件监控页配置（PRD v2.0 二、在线监测）
// 部件 → 数据字典子系统分组 + 关联能效指标 + 页面标题
// ============================================================

export interface MonitorSectionDef {
  key: string
  title: string
  subtitle: string
  /** 数据字典 tsd_parameters.subsystem 分组 */
  subsystems: string[]
  /** analysisStore.efficiency.indicators 中关联的能效指标名 */
  indicators: string[]
  /** 测点趋势默认勾选的参数 key（实时数据 parameters 的 key） */
  defaultTrendKeys: string[]
}

export const MONITOR_SECTIONS: Record<string, MonitorSectionDef> = {
  compressor: {
    key: 'compressor',
    title: '压气机',
    subtitle: 'Compressor',
    subsystems: ['压气机'],
    indicators: ['压气机效率'],
    defaultTrendKeys: ['压气机出口温度_T2', '压气机出口压力_P2'],
  },
  combustion: {
    key: 'combustion',
    title: '燃烧室',
    subtitle: 'Combustor',
    subsystems: ['燃烧室'],
    indicators: ['燃烧效率'],
    defaultTrendKeys: ['透平进口温度_T3', '天然气瞬时流量'],
  },
  turbine: {
    key: 'turbine',
    title: '透平',
    subtitle: 'Turbine',
    subsystems: ['透平'],
    indicators: ['透平效率'],
    defaultTrendKeys: ['透平出口温度_T4', '透平出口压力_P4'],
  },
  generator: {
    key: 'generator',
    title: '发电机',
    subtitle: 'Generator',
    subsystems: ['发电机'],
    indicators: [],
    defaultTrendKeys: ['发电机有功功率'],
  },
  auxiliary: {
    key: 'auxiliary',
    title: '辅机',
    subtitle: 'Auxiliary Systems',
    subsystems: ['汽机', '余热锅炉', '辅助', '环境', '其他'],
    indicators: [],
    defaultTrendKeys: ['汽机发电功率', '主蒸汽温度'],
  },
}
