<script setup lang="ts">
// 历史耗差 — 按时间段执行三区间耗差分析（复用 /analysis/historical-loss）
import { ref, onMounted, computed } from 'vue'
import VChart from 'vue-echarts'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { BarChart } from 'echarts/charts'
import {
  TitleComponent, TooltipComponent, LegendComponent, GridComponent,
} from 'echarts/components'
import * as api from '../api'
import type { LossAnalysisResult } from '../types'
import { ElMessage } from 'element-plus'

use([CanvasRenderer, BarChart, TitleComponent, TooltipComponent, LegendComponent, GridComponent])

const loading = ref(false)
const lossMode = ref<'coal' | 'optimal'>('coal')
const aggregation = ref('1h')
const dateRange = ref<[Date, Date] | null>(null)
const result = ref<LossAnalysisResult | null>(null)

const modeLabel = computed(() => (lossMode.value === 'optimal' ? '对标最优' : '对标基准'))

function defaultRange(): [Date, Date] {
  const end = new Date()
  const start = new Date(end.getTime() - 7 * 24 * 3600 * 1000)
  return [start, end]
}

const fmt = (d: Date) => {
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:00`
}

// 顶层（主区间）分解结果；zoned 结果时 total/subsystems/factor_ranking 已是主区间
const totalMain = computed(() => result.value?.total?.main_value ?? null)

const factorRows = computed(() => {
  const ranking = result.value?.factor_ranking
  if (Array.isArray(ranking) && ranking.length) {
    return ranking.map((f: any) => ({
      name: f.name || '',
      subsystem: f.subsystem || '',
      value: f.value ?? null,
      referValue: f.referValue ?? null,
      main_value: f.main_value ?? null,
    }))
  }
  const rows: any[] = []
  for (const s of (result.value as any)?.subsystems || []) {
    for (const f of s.factors || []) {
      rows.push({ name: f.name, subsystem: s.name, value: f.value, referValue: f.referValue, main_value: f.main_value })
    }
  }
  return rows
})

const barOption = computed(() => {
  const data = factorRows.value
    .filter(r => r.main_value != null)
    .sort((a, b) => Math.abs(b.main_value!) - Math.abs(a.main_value!))
  if (!data.length) return {}
  return {
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    grid: { left: 130, right: 40, top: 20, bottom: 30 },
    xAxis: { type: 'value', name: 'g/kWh' },
    yAxis: { type: 'category', data: data.map(d => d.name), axisLabel: { fontSize: 11 } },
    series: [{
      name: modeLabel.value, type: 'bar',
      data: data.map(d => d.main_value),
      itemStyle: { color: '#409eff' }, barMaxWidth: 18,
      label: { show: true, position: 'right', fontSize: 10 },
    }],
  }
})

const subsystemOption = computed(() => {
  const subs = (result.value?.subsystems || []).filter((s: any) => s.main_value != null)
  if (!subs.length) return {}
  return {
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    grid: { left: 40, right: 40, top: 30, bottom: 30 },
    xAxis: { type: 'category', data: subs.map((s: any) => s.name), axisLabel: { fontSize: 11 } },
    yAxis: { type: 'value', name: 'g/kWh' },
    series: [{
      name: modeLabel.value, type: 'bar',
      data: subs.map((s: any) => s.main_value),
      itemStyle: { color: (p: any) => (p.value >= 0 ? '#f56c6c' : '#67c23a') },
      barMaxWidth: 40,
      label: { show: true, position: 'top', fontSize: 10 },
    }],
  }
})

const zoneDistribution = computed(() => {
  const zd = (result.value as any)?.zone_distribution
  if (!zd) return []
  return ['zone1', 'zone2', 'zone3'].map(k => ({
    key: k,
    ...zd[k],
  }))
})

async function handleRun() {
  if (!dateRange.value) {
    ElMessage.warning('请选择时间范围')
    return
  }
  loading.value = true
  try {
    const res = await api.runHistoricalLossAnalysis({
      start: fmt(dateRange.value[0]),
      end: fmt(dateRange.value[1]),
      aggregation: aggregation.value,
      mode: lossMode.value,
    })
    if (res.error) {
      ElMessage.error(res.error)
      result.value = null
    } else {
      result.value = res.result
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
  <div class="page-history-loss">
    <div class="page-header">
      <el-date-picker
        v-model="dateRange"
        type="datetimerange"
        range-separator="至"
        start-placeholder="开始时间"
        end-placeholder="结束时间"
        style="width: 360px"
      />
      <el-select v-model="aggregation" style="width: 120px">
        <el-option value="raw" label="原始值" />
        <el-option value="1h" label="小时聚合" />
        <el-option value="1d" label="天聚合" />
      </el-select>
      <el-radio-group v-model="lossMode" size="small">
        <el-radio-button value="coal">对标基准</el-radio-button>
        <el-radio-button value="optimal">对标最优</el-radio-button>
      </el-radio-group>
      <el-button type="primary" :loading="loading" @click="handleRun">执行分析</el-button>
      <span v-if="totalMain != null" class="total-loss">
        综合能耗偏差（{{ modeLabel }}）:
        <strong :style="{ color: totalMain > 0 ? '#f56c6c' : '#67c23a' }">{{ totalMain }}</strong> g/kWh
      </span>
    </div>

    <!-- 负荷区间分布（三区间策略时展示） -->
    <el-card v-if="zoneDistribution.length" shadow="never" class="zone-card">
      <template #header><span style="font-weight:600">负荷区间分布</span></template>
      <el-row :gutter="16">
        <el-col v-for="z in zoneDistribution" :key="z.key" :span="8">
          <div class="zone-item">
            <el-tag size="small" :type="z.key === 'zone1' ? 'info' : z.key === 'zone2' ? 'warning' : 'success'">
              {{ z.key === 'zone1' ? '低负荷 (<10%)' : z.key === 'zone2' ? '中间负荷 (10%~60%)' : '高负荷 (>60%)' }}
            </el-tag>
            <span class="zone-text">数据点 {{ z.count }}（{{ z.ratio }}%），平均负荷率 {{ z.avg_load_rate }}%</span>
          </div>
        </el-col>
      </el-row>
    </el-card>

    <el-row :gutter="16">
      <el-col :span="12">
        <el-card shadow="never" class="chart-card">
          <template #header><span style="font-weight:600">因素耗差对比（{{ modeLabel }}）</span></template>
          <VChart v-if="factorRows.length" :option="barOption" style="height:340px;width:100%;" autoresize />
          <el-empty v-else description="暂无数据" />
        </el-card>
      </el-col>
      <el-col :span="12">
        <el-card shadow="never" class="chart-card">
          <template #header><span style="font-weight:600">子系统偏差（{{ modeLabel }}，主区间）</span></template>
          <VChart v-if="result?.subsystems?.length" :option="subsystemOption" style="height:340px;width:100%;" autoresize />
          <el-empty v-else description="暂无数据" />
        </el-card>
      </el-col>
    </el-row>

    <el-card shadow="never" class="table-card">
      <template #header><span style="font-weight:600">因素耗差明细（{{ modeLabel }}）</span></template>
      <el-table :data="factorRows" stripe size="small" max-height="420">
        <el-table-column type="index" label="#" width="50" />
        <el-table-column prop="name" label="因素" min-width="160" />
        <el-table-column prop="subsystem" label="归属子系统" width="130" />
        <el-table-column label="运行值" width="110" align="center">
          <template #default="{ row }">{{ row.value ?? '-' }}</template>
        </el-table-column>
        <el-table-column label="基准值" width="110" align="center">
          <template #default="{ row }">{{ row.referValue ?? '-' }}</template>
        </el-table-column>
        <el-table-column :label="modeLabel + ' (g/kWh)'" width="160" align="center">
          <template #default="{ row }">
            <span :style="{ color: (row.main_value ?? 0) > 0 ? '#f56c6c' : '#67c23a' }">{{ row.main_value ?? '-' }}</span>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-card v-if="result?.key_findings?.length" shadow="never" class="findings-card">
      <template #header><span style="font-weight:600">关键发现</span></template>
      <ul class="findings-list">
        <li v-for="(f, idx) in result.key_findings" :key="idx">{{ f }}</li>
      </ul>
    </el-card>
  </div>
</template>

<style scoped>
.page-history-loss {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding-bottom: 24px;
}
.page-header { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.total-loss { font-size: 14px; color: #606266; }
.chart-card, .table-card, .zone-card, .findings-card { border-radius: 8px; }
.zone-item { display: flex; align-items: center; gap: 8px; }
.zone-text { font-size: 13px; color: #606266; }
.findings-list { margin: 0; padding-left: 20px; }
.findings-list li { line-height: 1.8; color: #606266; font-size: 13px; }
</style>
