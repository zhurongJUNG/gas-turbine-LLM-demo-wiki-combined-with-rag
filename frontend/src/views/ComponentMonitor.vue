<script setup lang="ts">
// 部件监控页 — 压气机/燃烧室/透平/发电机/辅机 统一模板（PRD v2.0 二.2）
// 结构：效率指标卡（能效分析结果）→ 测点实时网格（30s 轮询）→ 测点趋势（历史时序查询）
import { ref, onMounted, onUnmounted, computed } from 'vue'
import VChart from 'vue-echarts'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { LineChart } from 'echarts/charts'
import {
  TooltipComponent, LegendComponent, GridComponent, DataZoomComponent,
} from 'echarts/components'
import * as api from '../api'
import { fetchRealtimeData, realtimeStore, runEfficiency, analysisStore } from '../stores'
import { MONITOR_SECTIONS } from './monitorConfig'
import type { EfficiencyIndicator } from '../types'

use([CanvasRenderer, LineChart, TooltipComponent, LegendComponent, GridComponent, DataZoomComponent])

const props = defineProps<{ component: string }>()

const section = computed(() => MONITOR_SECTIONS[props.component])

// ── 参数定义（数据字典） ──

interface ParamDefRow {
  id: string
  key: string
  name: string
  unit: string
  subsystem: string
  location: string
  normal_min: number | null
  normal_max: number | null
}

const paramDefs = ref<ParamDefRow[]>([])
const defsLoading = ref(false)

async function loadParamDefs() {
  defsLoading.value = true
  try {
    const res = await api.getParameters()
    const subs = new Set(section.value.subsystems)
    paramDefs.value = (res.parameters as any[])
      .filter(p => subs.has(p.subsystem))
      .map(p => ({
        id: p.id,
        key: p.key,
        name: p.name,
        unit: p.unit ?? '',
        subsystem: p.subsystem,
        location: p.location ?? '',
        normal_min: p.normal_min ?? null,
        normal_max: p.normal_max ?? null,
      }))
  } finally {
    defsLoading.value = false
  }
}

// ── 实时值（30s 轮询） ──

const lastUpdated = ref<string>('')
let pollTimer: number | undefined

interface ParamRow extends ParamDefRow {
  value: number | null
  outOfRange: boolean
}

const paramRows = computed<ParamRow[]>(() => {
  const params = realtimeStore.data?.parameters ?? {}
  return paramDefs.value.map(d => {
    const val = params[d.key] ?? null
    const out = val != null && d.normal_min != null && d.normal_max != null
      && (val < d.normal_min || val > d.normal_max)
    return { ...d, value: val, outOfRange: out }
  })
})

const groupedRows = computed(() => {
  // 辅机等含多个子系统的部件按 subsystem 分组展示
  const groups = new Map<string, ParamRow[]>()
  for (const row of paramRows.value) {
    if (!groups.has(row.subsystem)) groups.set(row.subsystem, [])
    groups.get(row.subsystem)!.push(row)
  }
  return [...groups.entries()].map(([sub, rows]) => ({ subsystem: sub, rows }))
})

const warningCount = computed(() => paramRows.value.filter(r => r.outOfRange).length)

async function pollRealtime() {
  await fetchRealtimeData()
  lastUpdated.value = realtimeStore.data?.timestamp?.slice(11, 19) ?? ''
}

// ── 效率指标（复用能效分析结果） ──

const efficiencyLoading = ref(false)
const indicatorCards = computed<{ name: string; ind: EfficiencyIndicator }[]>(() => {
  const indicators = analysisStore.efficiency?.indicators
  if (!indicators) return []
  return section.value.indicators
    .filter(name => indicators[name])
    .map(name => ({ name, ind: indicators[name] }))
})

function indicatorColor(ind: EfficiencyIndicator) {
  const dev = ind.value - ind.design
  // 偏差 >2% 视为劣化（效率类指标低于设计值则劣化）
  if (ind.design !== 0 && Math.abs(dev / ind.design) > 0.02) return '#f56c6c'
  return '#67c23a'
}

// ── 测点趋势（历史时序） ──

const trendKeys = ref<string[]>([])
const trendRange = ref<[Date, Date] | null>(null)
const trendLoading = ref(false)
const trendData = ref<{ times: string[]; series: Record<string, (number | null)[]> } | null>(null)

const fmt = (d: Date) => {
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}:00`
}

function defaultTrendRange(): [Date, Date] {
  const end = new Date()
  const start = new Date(end.getTime() - 24 * 3600 * 1000)
  return [start, end]
}

async function queryTrend() {
  if (!trendKeys.value.length || !trendRange.value) {
    return
  }
  trendLoading.value = true
  try {
    const res = await api.queryTimeSeries({
      parameter_keys: trendKeys.value,
      start: fmt(trendRange.value[0]),
      end: fmt(trendRange.value[1]),
      aggregation: '5min',
    })
    // 后端返回列式结构：data['timestamp'] + data[key]
    const data = res.data || {}
    const times: string[] = ((data['timestamp'] as string[]) || []).map(
      (t: string) => String(t).slice(11, 19) || String(t),
    )
    const series: Record<string, (number | null)[]> = {}
    for (const k of trendKeys.value) {
      series[k] = ((data[k] as (number | null)[]) || []).map(v => (typeof v === 'number' ? v : null))
    }
    trendData.value = { times, series }
  } finally {
    trendLoading.value = false
  }
}

const trendOption = computed(() => {
  if (!trendData.value || !trendData.value.times.length) return {}
  const keyName = new Map(paramDefs.value.map(p => [p.key, p.name]))
  return {
    tooltip: { trigger: 'axis' },
    legend: { top: 0, type: 'scroll' },
    grid: { left: 60, right: 30, top: 36, bottom: 60 },
    xAxis: { type: 'category', data: trendData.value.times },
    yAxis: { type: 'value', scale: true },
    dataZoom: [{ type: 'inside' }, { type: 'slider', height: 18, bottom: 8 }],
    series: trendKeys.value.map(k => ({
      name: keyName.get(k) || k,
      type: 'line' as const,
      smooth: true,
      showSymbol: false,
      data: trendData.value!.series[k],
    })),
  }
})

onMounted(async () => {
  await loadParamDefs()
  // 默认勾选配置中的趋势测点（存在才勾）
  const valid = new Set(paramDefs.value.map(p => p.key))
  trendKeys.value = section.value.defaultTrendKeys.filter(k => valid.has(k))
  trendRange.value = defaultTrendRange()

  pollRealtime()
  pollTimer = window.setInterval(pollRealtime, 30_000)

  if (!analysisStore.efficiency) {
    efficiencyLoading.value = true
    await runEfficiency()
    efficiencyLoading.value = false
  }

  queryTrend()
})

onUnmounted(() => {
  if (pollTimer) window.clearInterval(pollTimer)
})
</script>

<template>
  <div v-if="section" class="page-component-monitor">
    <!-- Header -->
    <div class="page-header">
      <div>
        <span class="comp-title">{{ section.title }}</span>
        <span class="comp-subtitle">{{ section.subtitle }}</span>
      </div>
      <div class="header-right">
        <el-tag v-if="warningCount > 0" type="danger" effect="dark">{{ warningCount }} 项测点偏离</el-tag>
        <el-tag v-else type="success" effect="plain">测点正常</el-tag>
        <span class="update-time" v-if="lastUpdated">更新时间 {{ lastUpdated }}</span>
        <el-button size="small" :loading="efficiencyLoading" @click="runEfficiency()">刷新指标</el-button>
      </div>
    </div>

    <!-- 效率指标卡 -->
    <el-row v-if="indicatorCards.length" :gutter="16">
      <el-col v-for="card in indicatorCards" :key="card.name" :span="8">
        <el-card shadow="hover" class="ind-card" :body-style="{ padding: '16px' }">
          <div class="ind-name">{{ card.name }}</div>
          <div class="ind-value-row">
            <span class="ind-value" :style="{ color: indicatorColor(card.ind) }">{{ card.ind.value.toFixed(2) }}</span>
            <span class="ind-unit">{{ card.ind.unit }}</span>
          </div>
          <div class="ind-meta">
            设计值 {{ card.ind.design }}{{ card.ind.unit }} |
            偏差率 {{ card.ind.design ? ((card.ind.value - card.ind.design) / card.ind.design * 100).toFixed(2) : '--' }}%
          </div>
        </el-card>
      </el-col>
    </el-row>

    <!-- 测点实时网格 -->
    <el-card shadow="never" class="grid-card" v-loading="defsLoading">
      <template #header><span style="font-weight:600">SCADA 测点实时值</span></template>
      <template v-for="group in groupedRows" :key="group.subsystem">
        <div v-if="groupedRows.length > 1" class="group-title">{{ group.subsystem }}</div>
        <el-table :data="group.rows" size="small" stripe>
          <el-table-column prop="name" label="测点" min-width="180" />
          <el-table-column prop="location" label="位置" width="140" show-overflow-tooltip />
          <el-table-column label="实时值" width="130" align="center">
            <template #default="{ row }">
              <span
                :style="{ color: row.outOfRange ? '#f56c6c' : '#303133', fontWeight: row.outOfRange ? 600 : 400 }"
              >{{ row.value != null ? row.value.toFixed(1) : '--' }}</span>
              <span class="p-unit">{{ row.unit }}</span>
            </template>
          </el-table-column>
          <el-table-column label="正常范围" width="150" align="center">
            <template #default="{ row }">
              <span v-if="row.normal_min != null">{{ row.normal_min }} ~ {{ row.normal_max }}</span>
              <span v-else style="color:#c0c4cc">-</span>
            </template>
          </el-table-column>
          <el-table-column label="状态" width="90" align="center">
            <template #default="{ row }">
              <el-tag v-if="row.outOfRange" type="danger" size="small">偏离</el-tag>
              <el-tag v-else-if="row.value != null" type="success" size="small" effect="plain">正常</el-tag>
              <el-tag v-else type="info" size="small" effect="plain">无数据</el-tag>
            </template>
          </el-table-column>
        </el-table>
      </template>
      <el-empty v-if="!defsLoading && !paramRows.length" description="数据字典中暂无该部件的测点定义" />
    </el-card>

    <!-- 测点趋势 -->
    <el-card shadow="never" class="trend-card">
      <template #header>
        <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap">
          <span style="font-weight:600">测点趋势</span>
          <el-select
            v-model="trendKeys"
            multiple
            filterable
            collapse-tags
            placeholder="选择测点"
            style="width: 420px"
            @change="queryTrend"
          >
            <el-option v-for="p in paramDefs" :key="p.key" :label="p.name" :value="p.key" />
          </el-select>
          <el-date-picker
            v-model="trendRange"
            type="datetimerange"
            range-separator="至"
            start-placeholder="开始"
            end-placeholder="结束"
            style="width: 340px"
            @change="queryTrend"
          />
          <el-button size="small" :loading="trendLoading" @click="queryTrend">查询</el-button>
        </div>
      </template>
      <VChart v-if="trendData && trendData.times.length" :option="trendOption" style="height:340px;width:100%;" autoresize />
      <el-empty v-else description="请选择测点和时间范围查询趋势" />
    </el-card>
  </div>
</template>

<style scoped>
.page-component-monitor {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding-bottom: 24px;
}

.page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
}

.comp-title { font-size: 20px; font-weight: 600; color: #303133; }
.comp-subtitle { font-size: 13px; color: #909399; margin-left: 10px; }
.header-right { display: flex; align-items: center; gap: 12px; }
.update-time { font-size: 12px; color: #909399; }

.ind-card { border-radius: 8px; }
.ind-name { font-size: 13px; color: #606266; }
.ind-value-row { display: flex; align-items: baseline; gap: 6px; margin: 6px 0 4px; }
.ind-value { font-size: 28px; font-weight: 700; }
.ind-unit { font-size: 13px; color: #909399; }
.ind-meta { font-size: 12px; color: #909399; }

.grid-card, .trend-card { border-radius: 8px; }
.group-title {
  font-size: 14px;
  font-weight: 600;
  color: #409eff;
  margin: 14px 0 8px;
}
.p-unit { font-size: 12px; color: #909399; margin-left: 4px; }
</style>
