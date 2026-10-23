<script setup lang="ts">
// 运行监督（PRD v2.0 四.1）— 数据集异动分析：实际/预测/残差曲线（异常标红）
// + 事件分类告警列表。测点实时运行图由在线监测模块承担，此处为历史数据集驱动的深度分析。
import { ref, onMounted, onUnmounted, computed, watch } from 'vue'
import VChart from 'vue-echarts'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { LineChart, ScatterChart } from 'echarts/charts'
import {
  TooltipComponent, LegendComponent, GridComponent, DataZoomComponent,
} from 'echarts/components'
import * as api from '../api'
import type { DiagnosisDataset, DiagnosisSummary, DiagnosisSeries, DiagnosisModel, DiagnosisField, DiagnosisRealtimeTag } from '../api'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Upload, Delete, VideoPlay, Link } from '@element-plus/icons-vue'

use([CanvasRenderer, LineChart, ScatterChart, TooltipComponent, LegendComponent, GridComponent, DataZoomComponent])

// ── 数据来源 / 算法选择 ──
const mode = ref<'dataset' | 'realtime'>('dataset')
const models = ref<DiagnosisModel[]>([])
const selectedModel = ref('')            // 算法 mid；'' 仅数据集模式可用（自动检测）
const unitId = ref('GT-01')
const timeRange = ref<[Date, Date] | null>(null)
const fieldsLoading = ref(false)
const fields = ref<DiagnosisField[]>([])
const realtimeTags = ref<DiagnosisRealtimeTag[]>([])
const mappingState = ref<Record<string, string>>({})   // 算法 tag → 实时 parameter_key
const mappingVisible = ref(false)
const fieldSearch = ref('')

const modelOptions = computed(() => models.value.filter(m => m.registered && m.status === 'enabled'))
const mappedCount = computed(() => fields.value.filter(f => mappingState.value[f.tag]).length)
const filteredFields = computed(() => {
  const q = fieldSearch.value.trim().toLowerCase()
  if (!q) return fields.value
  return fields.value.filter(f => f.tag.toLowerCase().includes(q) || f.name.toLowerCase().includes(q))
})

async function loadModels() {
  const res = await api.getDiagnosisModels()
  models.value = res.models
  if (modelOptions.value.length && !modelOptions.value.some(m => m.mid === selectedModel.value)) {
    selectedModel.value = modelOptions.value[0].mid
  }
}

async function loadFields() {
  if (!selectedModel.value) { fields.value = []; mappingState.value = {}; return }
  fieldsLoading.value = true
  try {
    const res = await api.getDiagnosisModelFields(selectedModel.value, unitId.value)
    fields.value = res.required
    realtimeTags.value = res.realtime_tags
    mappingState.value = {}
    for (const f of res.required) {
      if (f.match) mappingState.value[f.tag] = f.match.key
    }
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '字段清单加载失败')
  } finally {
    fieldsLoading.value = false
  }
}

watch([mode, selectedModel], ([m]) => {
  if (m === 'realtime') loadFields()
})

// ── 数据集与任务 ──
const datasets = ref<DiagnosisDataset[]>([])
const selectedFile = ref('')
const analyzing = ref(false)
const stage = ref('')
const progress = ref(0)
const summary = ref<DiagnosisSummary | null>(null)
let pollTimer: number | undefined

async function loadDatasets() {
  const res = await api.getDiagnosisDatasets()
  datasets.value = res.datasets
}

async function handleUpload(file: File) {
  try {
    await api.uploadDiagnosisDataset(file)
    ElMessage.success('上传成功')
    await loadDatasets()
    selectedFile.value = file.name
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '上传失败')
  }
  return false
}

async function removeDataset(name: string) {
  await ElMessageBox.confirm(`确认删除数据集「${name}」？`, '删除确认', { type: 'warning' })
  try {
    await api.deleteDiagnosisDataset(name)
    ElMessage.success('已删除')
    await loadDatasets()
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '删除失败')
  }
}

function fmtTime(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
}

async function startAnalysis() {
  let payload: Parameters<typeof api.startDiagnosisAnalysis>[0]
  if (mode.value === 'realtime') {
    if (!selectedModel.value) {
      ElMessage.warning('实时分析需要选择算法')
      return
    }
    if (!timeRange.value) {
      ElMessage.warning('请选择时间范围')
      return
    }
    const missing = fields.value.filter(f => !mappingState.value[f.tag])
    if (missing.length) {
      ElMessage.warning(`有 ${missing.length} 个算法必需字段未匹配实时标签（如 ${missing[0].name}），请先完成字段匹配`)
      mappingVisible.value = true
      return
    }
    payload = {
      mode: 'realtime',
      model_id: selectedModel.value,
      unit_id: unitId.value,
      start: fmtTime(timeRange.value[0]),
      end: fmtTime(timeRange.value[1]),
      tag_mapping: { ...mappingState.value },
    }
  } else {
    if (!selectedFile.value) {
      ElMessage.warning('请先选择数据集')
      return
    }
    payload = { mode: 'dataset', file_name: selectedFile.value }
    if (selectedModel.value) payload.model_id = selectedModel.value
  }
  analyzing.value = true
  progress.value = 0
  stage.value = '提交任务'
  try {
    const { job_id } = await api.startDiagnosisAnalysis(payload)
    pollTimer = window.setInterval(async () => {
      const job = await api.getDiagnosisJob(job_id)
      stage.value = job.stage
      progress.value = job.progress
      if (job.status === 'done') {
        stopPoll()
        summary.value = await api.getDiagnosisSummary(job.result_id!)
        pickDefaultTags()
        ElMessage.success(`分析完成：${summary.value.alert_total} 条告警`)
      } else if (job.status === 'error') {
        stopPoll()
        ElMessage.error(job.error || '分析失败')
      }
    }, 2000)
  } catch (e) {
    analyzing.value = false
    ElMessage.error(e instanceof Error ? e.message : '提交失败')
  }
}

function stopPoll() {
  if (pollTimer) window.clearInterval(pollTimer)
  pollTimer = undefined
  analyzing.value = false
}

// ── 测点曲线 ──
const seriesCache = ref<Record<string, DiagnosisSeries>>({})
const trendTags = ref<string[]>([])     // 趋势图叠加的测点
const focusTag = ref('')                // 三联图焦点测点
const seriesLoading = ref(false)

const modelTags = computed(() => (summary.value?.tags ?? []).filter(t => !t.ref))
const refTags = computed(() => (summary.value?.tags ?? []).filter(t => t.ref))

function pickDefaultTags() {
  seriesCache.value = {}
  const top = [...modelTags.value].filter(t => t.anomaly_count > 0).slice(0, 2)
  trendTags.value = top.length ? top.map(t => t.tag) : modelTags.value.slice(0, 2).map(t => t.tag)
  focusTag.value = trendTags.value[0] ?? ''
  loadSeries()
}

async function loadSeries() {
  const need = new Set([...trendTags.value, focusTag.value].filter(Boolean))
  const missing = [...need].filter(t => !seriesCache.value[t])
  if (!missing.length) return
  seriesLoading.value = true
  try {
    const rid = summary.value!.result_id
    await Promise.all(missing.map(async t => {
      seriesCache.value[t] = await api.getDiagnosisSeries(rid, t)
    }))
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '曲线加载失败')
  } finally {
    seriesLoading.value = false
  }
}

// 趋势图：多测点 actual + 异常点红色散点
const trendOption = computed(() => {
  const tags = trendTags.value.map(t => seriesCache.value[t]).filter(Boolean)
  if (!tags.length) return {}
  const dates = tags[0].dates
  const series: any[] = tags.map(s => ({
    name: s.name, type: 'line', smooth: true, showSymbol: false,
    data: s.actual.map((v, i) => [dates[i], v]),
    lineStyle: { width: 1.5 },
  }))
  for (const s of tags) {
    const pts = s.actual.map((v, i) => [dates[i], v, s.name]).filter((_, i) => s.anomaly[i] === 1) as any[]
    if (pts.length) {
      series.push({
        name: `${s.name} 异常`, type: 'scatter', data: pts,
        symbolSize: 5, itemStyle: { color: '#d03b3b' }, tooltip: { formatter: (p: any) => `${p.data[2]}<br/>${p.data[0]}<br/>值 ${p.data[1]}（异常）` },
      })
    }
  }
  return {
    tooltip: { trigger: 'axis' },
    legend: { top: 0, type: 'scroll' },
    grid: { left: 60, right: 30, top: 36, bottom: 60 },
    xAxis: { type: 'category', data: dates },
    yAxis: { type: 'value', scale: true },
    dataZoom: [{ type: 'inside' }, { type: 'slider', height: 18, bottom: 8 }],
    series,
  }
})

// 三联图：焦点测点 actual / pred / 区间带 + 残差
const focusOption = computed(() => {
  const s = seriesCache.value[focusTag.value]
  if (!s || s.is_ref) return {}
  const dates = s.dates
  const band: any[] = []
  if (s.lower && s.upper) {
    for (let i = 0; i < dates.length; i++) {
      if (s.lower[i] != null && s.upper[i] != null) band.push([dates[i], s.lower[i], s.upper[i]])
    }
  }
  return {
    tooltip: { trigger: 'axis' },
    legend: { top: 0 },
    grid: [
      { left: 60, right: 30, top: 36, height: '45%' },
      { left: 60, right: 30, top: '68%', height: '22%' },
    ],
    xAxis: [
      { type: 'category', data: dates, gridIndex: 0 },
      { type: 'category', data: dates, gridIndex: 1 },
    ],
    yAxis: [
      { type: 'value', scale: true, name: '实际/预测' },
      { type: 'value', scale: true, gridIndex: 1, name: '残差' },
    ],
    dataZoom: [{ type: 'inside' }, { type: 'slider', height: 18, bottom: 8 }],
    series: [
      {
        name: '实际值', type: 'line', smooth: true, showSymbol: false,
        data: s.actual.map((v, i) => [dates[i], v]), lineStyle: { width: 1.6, color: '#2a78d6' },
        markArea: band.length ? {
          silent: true,
          itemStyle: { color: 'rgba(250,200,90,0.15)' },
          data: band.map(b => [{ xAxis: b[0], yAxis: b[1] }, { xAxis: b[0], yAxis: b[2] }]),
        } : undefined,
      },
      {
        name: '预测值', type: 'line', smooth: true, showSymbol: false,
        data: s.pred.map((v, i) => [dates[i], v]).filter(p => p[1] != null),
        lineStyle: { width: 1.2, type: 'dashed', color: '#eb6834' },
      },
      {
        name: '异常点', type: 'scatter',
        data: s.actual.map((v, i) => (s.anomaly[i] === 1 ? [dates[i], v] : null)).filter(Boolean),
        symbolSize: 5, itemStyle: { color: '#d03b3b' },
      },
      {
        name: '残差', type: 'line', xAxisIndex: 1, yAxisIndex: 1, smooth: true, showSymbol: false,
        data: s.residual.map((v, i) => [dates[i], v]).filter(p => p[1] != null),
        lineStyle: { width: 1, color: '#909399' },
        markLine: {
          silent: true, symbol: 'none',
          data: [
            { yAxis: 4, lineStyle: { color: '#d03b3b', type: 'dashed' }, label: { formatter: '+4' } },
            { yAxis: -4, lineStyle: { color: '#d03b3b', type: 'dashed' }, label: { formatter: '-4' } },
          ],
        },
      },
    ],
  }
})

// ── 事件分组 ──
const eventGroups = computed(() => {
  const events = summary.value?.events ?? []
  const map = new Map<string, typeof events>()
  for (const ev of events) {
    if (!map.has(ev.label)) map.set(ev.label, [])
    map.get(ev.label)!.push(ev)
  }
  return [...map.entries()].map(([label, list]) => ({ label, list }))
})

const alertById = computed(() => {
  const m = new Map<string, any>()
  for (const a of summary.value?.alerts ?? []) m.set(a.alert_id, a)
  return m
})

const reportHtml = (rid: string) => window.open(api.diagnosisReportUrl(rid), '_blank')

onMounted(async () => {
  await loadModels()
  await loadDatasets()
  // 恢复最近一次分析结果
  try {
    const { summary: s } = await api.getLatestDiagnosis()
    if (s) {
      summary.value = s
      selectedFile.value = s.file
      pickDefaultTags()
    }
  } catch { /* ignore */ }
})

onUnmounted(stopPoll)
</script>

<template>
  <div class="page-supervision">
    <!-- 工具栏 -->
    <el-card shadow="never" class="toolbar-card">
      <div class="toolbar">
        <el-select v-model="selectedModel" filterable placeholder="选择算法" style="width: 300px">
          <el-option v-if="mode === 'dataset'" value="" label="自动检测算法（按数据列前缀）" />
          <el-option v-for="m in modelOptions" :key="m.mid" :value="m.mid"
            :label="`${m.name}${m.version ? ' ' + m.version : ''}`">
            <span>{{ m.name }}</span>
            <span class="opt-meta">{{ m.type_label }} {{ m.version }}</span>
          </el-option>
        </el-select>
        <el-radio-group v-model="mode">
          <el-radio-button value="dataset">数据集</el-radio-button>
          <el-radio-button value="realtime">实时数据</el-radio-button>
        </el-radio-group>

        <template v-if="mode === 'dataset'">
          <el-select v-model="selectedFile" filterable placeholder="选择数据集" style="width: 300px">
            <el-option v-for="d in datasets" :key="d.name" :value="d.name"
              :label="`${d.name}（${d.kind === 'demo' ? '演示' : '上传'} ${d.size_mb}MB）`" />
          </el-select>
          <el-upload :show-file-list="false" accept=".xlsx" :before-upload="handleUpload" style="display:inline-block">
            <el-button :icon="Upload">上传数据集</el-button>
          </el-upload>
          <el-button v-if="selectedFile" :icon="Delete" circle size="small" @click="removeDataset(selectedFile)" />
        </template>

        <template v-else>
          <el-select v-model="unitId" style="width: 110px" @change="loadFields">
            <el-option value="GT-01" label="GT-01" />
          </el-select>
          <el-date-picker v-model="timeRange" type="datetimerange" range-separator="~"
            start-placeholder="开始时间" end-placeholder="结束时间" style="width: 360px" />
          <el-button :icon="Link" :loading="fieldsLoading" @click="mappingVisible = true">
            字段匹配
            <el-tag v-if="fields.length" size="small" :type="mappedCount === fields.length ? 'success' : 'danger'"
              style="margin-left: 4px;">{{ mappedCount }}/{{ fields.length }}</el-tag>
          </el-button>
        </template>

        <el-button type="primary" :icon="VideoPlay" :loading="analyzing" @click="startAnalysis">
          {{ analyzing ? '分析中' : '运行分析' }}
        </el-button>
        <el-button v-if="summary" size="small" @click="reportHtml(summary.result_id)">导出报告</el-button>
        <span v-if="summary" class="meta">
          {{ summary.file }} · {{ summary.rows }} 行 · {{ summary.date_range[0]?.slice(0, 16) }} ~ {{ summary.date_range[1]?.slice(0, 16) }}
        </span>
      </div>
      <el-progress v-if="analyzing" :percentage="progress" :stroke-width="6" style="margin-top:8px">
        {{ stage }}
      </el-progress>
    </el-card>

    <!-- 字段匹配（算法所需字段 ↔ 实时数据标签） -->
    <el-dialog v-model="mappingVisible" title="数据-算法字段匹配" width="760px" destroy-on-close>
      <div class="mapping-head">
        <span>算法必需字段 <b>{{ mappedCount }}/{{ fields.length }}</b> 已匹配；
          实时标签 <b>{{ realtimeTags.length }}</b> 个（{{ unitId }}）。自动匹配按名称进行，未匹配的请手动选择。</span>
        <el-input v-model="fieldSearch" placeholder="搜索算法字段" clearable style="width: 200px" />
      </div>
      <el-table :data="filteredFields" v-loading="fieldsLoading" size="small" max-height="480">
        <el-table-column label="算法字段" min-width="230">
          <template #default="{ row }">
            <div class="field-name">{{ row.name }}</div>
            <div class="field-tag">{{ row.tag }}</div>
          </template>
        </el-table-column>
        <el-table-column min-width="260">
          <template #header>
            <span>实时数据标签（{{ mappedCount === fields.length ? '全部匹配' : '待补全' }}）</span>
          </template>
          <template #default="{ row }">
            <el-select v-model="mappingState[row.tag]" filterable clearable
              placeholder="选择实时标签" style="width: 100%">
              <el-option v-for="t in realtimeTags" :key="t.key" :value="t.key"
                :label="`${t.name}（${t.points} 点）`">
                <span>{{ t.name }}</span>
                <span class="opt-meta">{{ t.key }}</span>
              </el-option>
            </el-select>
          </template>
        </el-table-column>
        <el-table-column label="数据范围" width="190">
          <template #default="{ row }">
            <span class="meta" v-if="realtimeTags.find(t => t.key === mappingState[row.tag])">
              {{ realtimeTags.find(t => t.key === mappingState[row.tag])!.first?.slice(0, 10) }}
              ~ {{ realtimeTags.find(t => t.key === mappingState[row.tag])!.last?.slice(0, 10) }}
            </span>
          </template>
        </el-table-column>
      </el-table>
      <template #footer>
        <el-button @click="mappingVisible = false">关闭</el-button>
        <el-button type="primary" @click="mappingVisible = false">确定</el-button>
      </template>
    </el-dialog>

    <template v-if="summary">
      <!-- 概览指标 -->
      <el-row :gutter="12">
        <el-col :span="6"><el-card shadow="hover" class="stat-card"><div class="stat-num" style="color:#d03b3b">{{ summary.alert_total }}</div><div class="stat-label">告警总数</div></el-card></el-col>
        <el-col :span="6"><el-card shadow="hover" class="stat-card"><div class="stat-num" style="color:#e6a23c">{{ summary.events.length }}</div><div class="stat-label">事件窗</div></el-card></el-col>
        <el-col :span="6"><el-card shadow="hover" class="stat-card"><div class="stat-num" style="color:#409eff">{{ summary.tags.filter(t => t.anomaly_count > 0).length }}</div><div class="stat-label">异常测点</div></el-card></el-col>
        <el-col :span="6"><el-card shadow="hover" class="stat-card"><div class="stat-num" style="color:#909399">{{ summary.business.sensor_limit_n + summary.business.control_limit_n + summary.business.dead_point_n }}</div><div class="stat-label">业务类告警</div></el-card></el-col>
      </el-row>

      <!-- 测点选择 + 趋势 -->
      <el-card shadow="never" class="chart-card">
        <template #header>
          <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px">
            <span style="font-weight:600">测点运行趋势（异常点标红）</span>
            <el-select v-model="trendTags" multiple filterable collapse-tags placeholder="选择测点" style="width:420px" @change="loadSeries">
              <el-option-group label="模型测点">
                <el-option v-for="t in modelTags" :key="t.tag" :value="t.tag" :label="`${t.name}（异常 ${t.anomaly_count}）`" />
              </el-option-group>
              <el-option-group label="工况参考">
                <el-option v-for="t in refTags" :key="t.tag" :value="t.tag" :label="t.name" />
              </el-option-group>
            </el-select>
          </div>
        </template>
        <VChart v-if="trendTags.length" v-loading="seriesLoading" :option="trendOption" style="height:340px;width:100%" autoresize />
        <el-empty v-else description="请选择测点" />
      </el-card>

      <!-- 单测点三联图 -->
      <el-card shadow="never" class="chart-card">
        <template #header>
          <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px">
            <span style="font-weight:600">实际 / 预测 / 分位区间 + 残差（统一阈值 ±4）</span>
            <el-select v-model="focusTag" filterable placeholder="焦点测点" style="width:280px" @change="loadSeries">
              <el-option v-for="t in modelTags" :key="t.tag" :value="t.tag" :label="t.name" />
            </el-select>
          </div>
        </template>
        <VChart v-if="focusTag && !seriesCache[focusTag]?.is_ref" v-loading="seriesLoading" :option="focusOption" style="height:420px;width:100%" autoresize />
        <el-empty v-else description="请选择模型测点查看实际/预测/残差对比" />
      </el-card>

      <!-- 事件分组告警 -->
      <el-card shadow="never" class="events-card">
        <template #header><span style="font-weight:600">事件分组告警（按分散度组合状态切分）</span></template>
        <el-collapse>
          <el-collapse-item v-for="g in eventGroups" :key="g.label" :title="`${g.label}（${g.list.length} 个事件）`">
            <div v-for="ev in g.list" :key="ev.no" class="event-item">
              <div class="event-head">
                <el-tag size="small" type="warning">事件 #{{ ev.no }}</el-tag>
                <span class="event-time">{{ ev.start.slice(0, 16) }} ~ {{ ev.end.slice(0, 16) }}</span>
                <el-tag v-if="ev.load_sync" size="small" type="danger">随负荷同步增长</el-tag>
                <span class="event-alerts">关联告警 {{ ev.alert_ids.length }} 条</span>
              </div>
              <el-table :data="ev.alert_ids.map(id => alertById.get(id)).filter(Boolean)" size="small" stripe>
                <el-table-column prop="tag_name" label="测点" min-width="160" />
                <el-table-column prop="type_label" label="类型" width="120" />
                <el-table-column label="起止" min-width="200">
                  <template #default="{ row }">{{ row.start_time.slice(5, 16) }} ~ {{ row.end_time.slice(5, 16) }}</template>
                </el-table-column>
                <el-table-column label="持续(min)" width="90" align="center">
                  <template #default="{ row }">{{ row.duration_min }}</template>
                </el-table-column>
                <el-table-column label="最大残差" width="90" align="center">
                  <template #default="{ row }">
                    <span :style="{ color: (row.metrics?.max_abs_res ?? 0) > 10 ? '#d03b3b' : '#e6a23c' }">
                      {{ row.metrics?.max_abs_res ?? '-' }}
                    </span>
                  </template>
                </el-table-column>
                <el-table-column label="级别" width="80" align="center">
                  <template #default="{ row }">
                    <el-tag :type="row.severity === 'critical' ? 'danger' : 'warning'" size="small">{{ row.severity === 'critical' ? '严重' : '警告' }}</el-tag>
                  </template>
                </el-table-column>
              </el-table>
            </div>
          </el-collapse-item>
        </el-collapse>
        <el-empty v-if="!eventGroups.length" description="无事件告警" />
      </el-card>
    </template>

    <el-empty v-else-if="!analyzing" description="选择数据集或实时数据并运行分析，或等待最近分析结果加载" />
  </div>
</template>

<style scoped>
.page-supervision { display: flex; flex-direction: column; gap: 14px; padding-bottom: 24px; }
.toolbar { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.meta { font-size: 12px; color: #909399; }
.opt-meta { float: right; font-size: 12px; color: #909399; margin-left: 12px; }
.mapping-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 10px; font-size: 13px; color: #606266; flex-wrap: wrap; }
.field-name { font-size: 13px; }
.field-tag { font-size: 11px; color: #909399; font-family: Consolas, monospace; }
.stat-card { border-radius: 8px; text-align: center; }
.stat-num { font-size: 30px; font-weight: 700; line-height: 1.4; }
.stat-label { font-size: 13px; color: #909399; }
.chart-card, .events-card { border-radius: 8px; }
.event-item { margin-bottom: 14px; }
.event-head { display: flex; align-items: center; gap: 8px; margin-bottom: 6px; flex-wrap: wrap; }
.event-time { font-size: 13px; color: #606266; }
.event-alerts { font-size: 12px; color: #909399; }
</style>
