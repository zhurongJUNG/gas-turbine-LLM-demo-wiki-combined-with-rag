<script setup lang="ts">
// 每日耗差 — 按日汇总各损失因素耗差，日趋势 + 因素对比（/analysis/daily-loss）
import { ref, onMounted, computed } from 'vue'
import VChart from 'vue-echarts'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { LineChart, BarChart } from 'echarts/charts'
import {
  TitleComponent, TooltipComponent, LegendComponent, GridComponent,
  DataZoomComponent,
} from 'echarts/components'
import { http } from '../api'
import { ElMessage } from 'element-plus'

use([CanvasRenderer, LineChart, BarChart, TitleComponent, TooltipComponent, LegendComponent, GridComponent, DataZoomComponent])

interface DailyFactor { name: string; main_value: number | null }
interface DailyItem {
  date: string
  total_main_value: number | null
  total_coal_loss: number | null
  total_optimal_loss: number | null
  point_count: number
  zone_strategy?: string
  top_factors: DailyFactor[]
}
interface DailyResult {
  mode: string
  eval_mode: string
  period: { start: string; end: string }
  factor_names: string[]
  days: DailyItem[]
}

const loading = ref(false)
const lossMode = ref<'coal' | 'optimal'>('coal')
const dateRange = ref<[Date, Date] | null>(null)
const result = ref<DailyResult | null>(null)
const selectedFactors = ref<string[]>([])

const modeLabel = computed(() => (lossMode.value === 'optimal' ? '对标最优' : '对标基准'))
const days = computed(() => result.value?.days ?? [])
const dateList = computed(() => days.value.map(d => d.date))

function defaultRange(): [Date, Date] {
  const end = new Date()
  const start = new Date(end.getTime() - 13 * 24 * 3600 * 1000)
  return [start, end]
}

const fmtDate = (d: Date) => {
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`
}

// ── 日总量趋势 ──
const totalTrendOption = computed(() => {
  if (!days.value.length) return {}
  return {
    tooltip: { trigger: 'axis' },
    grid: { left: 60, right: 30, top: 30, bottom: 50 },
    xAxis: { type: 'category', data: dateList.value },
    yAxis: { type: 'value', name: 'g/kWh' },
    dataZoom: [{ type: 'inside' }, { type: 'slider', height: 18, bottom: 8 }],
    series: [{
      name: `综合能耗偏差（${modeLabel.value}）`,
      type: 'line',
      data: days.value.map(d => d.total_main_value),
      smooth: true,
      itemStyle: { color: '#409eff' },
      areaStyle: { opacity: 0.08 },
      markLine: {
        silent: true,
        data: [{ yAxis: 0 }],
        lineStyle: { color: '#909399', type: 'dashed' },
      },
    }],
  }
})

// ── 因素日趋势（多序列） ──
const factorTrendOption = computed(() => {
  const list = days.value
  if (!list.length || !selectedFactors.value.length) return {}
  const series = selectedFactors.value.map(name => ({
    name,
    type: 'line' as const,
    smooth: true,
    data: list.map(d => {
      const f = d.top_factors.find(t => t.name === name)
      return f ? f.main_value : null
    }),
  }))
  return {
    tooltip: { trigger: 'axis' },
    legend: { top: 0, type: 'scroll' },
    grid: { left: 60, right: 30, top: 40, bottom: 50 },
    xAxis: { type: 'category', data: dateList.value },
    yAxis: { type: 'value', name: 'g/kWh' },
    dataZoom: [{ type: 'inside' }, { type: 'slider', height: 18, bottom: 8 }],
    series,
  }
})

// ── 最新一日因素构成 ──
const latestDay = computed(() => {
  const list = days.value.filter(d => d.top_factors.length)
  return list.length ? list[list.length - 1] : null
})

const latestBarOption = computed(() => {
  if (!latestDay.value) return {}
  const factors = [...latestDay.value.top_factors]
    .filter(f => f.main_value != null)
    .sort((a, b) => Math.abs(b.main_value!) - Math.abs(a.main_value!))
  if (!factors.length) return {}
  return {
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    grid: { left: 130, right: 40, top: 20, bottom: 30 },
    xAxis: { type: 'value', name: 'g/kWh' },
    yAxis: { type: 'category', data: factors.map(f => f.name), axisLabel: { fontSize: 11 } },
    series: [{
      name: modeLabel.value, type: 'bar',
      data: factors.map(f => f.main_value),
      itemStyle: { color: '#e6a23c' }, barMaxWidth: 18,
      label: { show: true, position: 'right', fontSize: 10 },
    }],
  }
})

async function handleRun() {
  if (!dateRange.value) {
    ElMessage.warning('请选择日期范围')
    return
  }
  loading.value = true
  try {
    const res = await http.post<{ tool: string; result?: DailyResult; error?: string }>(
      '/analysis/daily-loss',
      {
        start: fmtDate(dateRange.value[0]),
        end: fmtDate(dateRange.value[1]),
        mode: lossMode.value,
      },
      { timeout: 120000 },
    )
    if (res.data.error) {
      ElMessage.error(res.data.error)
      result.value = null
    } else if (res.data.result) {
      result.value = res.data.result
      // 默认勾选总耗差最大的 3 个因素
      const counter = new Map<string, number>()
      for (const d of res.data.result.days) {
        for (const f of d.top_factors) {
          counter.set(f.name, (counter.get(f.name) || 0) + Math.abs(f.main_value ?? 0))
        }
      }
      selectedFactors.value = [...counter.entries()]
        .sort((a, b) => b[1] - a[1])
        .slice(0, 3)
        .map(([name]) => name)
    }
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '分析失败')
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  dateRange.value = defaultRange()
  handleRun()
})
</script>

<template>
  <div class="page-daily-loss">
    <div class="page-header">
      <el-date-picker
        v-model="dateRange"
        type="daterange"
        range-separator="至"
        start-placeholder="开始日期"
        end-placeholder="结束日期"
        style="width: 280px"
      />
      <el-radio-group v-model="lossMode" size="small">
        <el-radio-button value="coal">对标基准</el-radio-button>
        <el-radio-button value="optimal">对标最优</el-radio-button>
      </el-radio-group>
      <el-button type="primary" :loading="loading" @click="handleRun">执行分析</el-button>
      <span class="hint">区间上限 31 天；每天按当日数据独立做偏差分解</span>
    </div>

    <el-card shadow="never" class="chart-card">
      <template #header><span style="font-weight:600">每日综合能耗偏差趋势（{{ modeLabel }}）</span></template>
      <VChart v-if="days.length" :option="totalTrendOption" style="height:300px;width:100%;" autoresize />
      <el-empty v-else description="暂无数据" />
    </el-card>

    <el-card shadow="never" class="chart-card">
      <template #header>
        <div style="display:flex;align-items:center;justify-content:space-between">
          <span style="font-weight:600">因素日趋势</span>
          <el-select
            v-model="selectedFactors"
            multiple
            collapse-tags
            placeholder="选择对比因素（每日 Top5 内）"
            style="width: 380px"
          >
            <el-option v-for="n in result?.factor_names || []" :key="n" :label="n" :value="n" />
          </el-select>
        </div>
      </template>
      <VChart v-if="selectedFactors.length" :option="factorTrendOption" style="height:300px;width:100%;" autoresize />
      <el-empty v-else description="请选择因素" />
    </el-card>

    <el-row :gutter="16">
      <el-col :span="14">
        <el-card shadow="never" class="table-card">
          <template #header><span style="font-weight:600">每日耗差明细</span></template>
          <el-table :data="days" stripe size="small" max-height="380">
            <el-table-column prop="date" label="日期" width="110" />
            <el-table-column label="综合偏差 (g/kWh)" width="140" align="center">
              <template #default="{ row }">
                <span :style="{ color: (row.total_main_value ?? 0) > 0 ? '#f56c6c' : '#67c23a' }">
                  {{ row.total_main_value ?? '-' }}
                </span>
              </template>
            </el-table-column>
            <el-table-column label="主要损失因素" min-width="220">
              <template #default="{ row }">
                <template v-if="row.top_factors.length">
                  <span v-for="(f, i) in row.top_factors.slice(0, 3)" :key="f.name">
                    {{ i > 0 ? '；' : '' }}{{ f.name }}（{{ f.main_value }}）
                  </span>
                </template>
                <span v-else style="color:#c0c4cc">无数据</span>
              </template>
            </el-table-column>
            <el-table-column prop="point_count" label="数据点" width="90" align="center" />
          </el-table>
        </el-card>
      </el-col>
      <el-col :span="10">
        <el-card shadow="never" class="chart-card">
          <template #header>
            <span style="font-weight:600">最新一日因素构成{{ latestDay ? `（${latestDay.date}）` : '' }}</span>
          </template>
          <VChart v-if="latestDay" :option="latestBarOption" style="height:340px;width:100%;" autoresize />
          <el-empty v-else description="暂无数据" />
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<style scoped>
.page-daily-loss {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding-bottom: 24px;
}
.page-header { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.hint { font-size: 12px; color: #909399; }
.chart-card, .table-card { border-radius: 8px; }
</style>
