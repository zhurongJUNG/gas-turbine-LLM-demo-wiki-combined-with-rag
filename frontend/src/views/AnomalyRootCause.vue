<script setup lang="ts">
// 异动根因分析（PRD v2.0 四.3）— 对全部告警发起 LLM 综合根因分析：
// 专家规则匹配 + 技术知识库摘录 + 事件窗数据摘要 → LLM 跨测点综合判断。
import { ref, onMounted, computed } from 'vue'
import * as api from '../api'
import type { DiagnosisLlmAnalysis, DiagnosisSummary } from '../api'
import { ElMessage } from 'element-plus'
import { MagicStick, Download } from '@element-plus/icons-vue'
import { renderMarkdown } from '../utils/markdown'

const summary = ref<DiagnosisSummary | null>(null)
const analysis = ref<DiagnosisLlmAnalysis | null>(null)
const loading = ref(false)
const focusTags = ref<string[]>([])

const answerHtml = computed(() => (analysis.value ? renderMarkdown(analysis.value.answer) : ''))

// 重点测点选项：异常点最多的模型测点
const focusOptions = computed(() =>
  (summary.value?.tags ?? []).filter(t => !t.ref && t.anomaly_count > 0).slice(0, 10))

async function loadLatest() {
  try {
    const { summary: s } = await api.getLatestDiagnosis()
    summary.value = s
  } catch { /* ignore */ }
}

async function runAnalysis() {
  if (!summary.value) {
    ElMessage.warning('请先在「运行监督」中完成一次数据分析')
    return
  }
  loading.value = true
  analysis.value = null
  try {
    analysis.value = await api.runDiagnosisLlmAnalysis(summary.value.result_id, focusTags.value)
    if (analysis.value.source === 'fallback') {
      ElMessage.warning('LLM 不可用，已降级为规则库兜底结果')
    } else {
      ElMessage.success(`分析完成（${(analysis.value.elapsed_ms / 1000).toFixed(1)}s）`)
    }
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '分析失败')
  } finally {
    loading.value = false
  }
}

function downloadReport() {
  if (summary.value) window.open(api.diagnosisReportUrl(summary.value.result_id), '_blank')
}

onMounted(loadLatest)
</script>

<template>
  <div class="page-anomaly-rc">
    <!-- 工具栏 -->
    <el-card shadow="never" class="toolbar-card">
      <div class="toolbar">
        <el-button type="primary" :icon="MagicStick" :loading="loading" @click="runAnalysis">
          {{ loading ? 'LLM 综合分析中…' : '对全部告警发起综合根因分析' }}
        </el-button>
        <el-select v-model="focusTags" multiple collapse-tags clearable placeholder="重点测点（可选，收窄数据面）" style="width: 360px">
          <el-option v-for="t in focusOptions" :key="t.tag" :value="t.tag" :label="t.name" />
        </el-select>
        <el-button v-if="analysis" :icon="Download" @click="downloadReport">下载报告</el-button>
        <span v-if="summary" class="meta">
          基于: {{ summary.file }} · {{ summary.alert_total }} 条告警 · {{ summary.events.length }} 个事件窗
        </span>
      </div>
    </el-card>

    <el-empty v-if="!summary && !loading" description="请先在「运行监督」中运行一次数据分析" />

    <template v-if="analysis">
      <el-row :gutter="14">
        <!-- 规则命中 -->
        <el-col :span="8">
          <el-card shadow="never" class="side-card">
            <template #header><span style="font-weight:600">命中专家规则（{{ analysis.rules_hit.length }}）</span></template>
            <div v-for="r in analysis.rules_hit" :key="r.id" class="rule-item">
              <div class="rule-head">
                <el-tag size="small" type="warning">{{ r.id }}</el-tag>
                <span class="rule-name">{{ r.name }}</span>
                <span class="rule-conf">{{ (r.confidence * 100).toFixed(0) }}%</span>
              </div>
              <div class="rule-text">{{ r.condition }}</div>
              <div class="rule-conc">→ {{ r.conclusion }}</div>
            </div>
            <el-empty v-if="!analysis.rules_hit.length" description="无命中规则" :image-size="60" />
          </el-card>
        </el-col>

        <!-- 知识库摘录 -->
        <el-col :span="8">
          <el-card shadow="never" class="side-card">
            <template #header><span style="font-weight:600">技术知识库摘录（{{ analysis.wiki_entries.length }}）</span></template>
            <div v-for="w in analysis.wiki_entries" :key="w.id" class="wiki-item">
              <div class="wiki-title">《{{ w.title }}》</div>
              <div class="wiki-excerpt">{{ w.excerpt }}…</div>
            </div>
            <el-empty v-if="!analysis.wiki_entries.length" description="知识库暂无相关词条（可在知识库上传相关文档）" :image-size="60" />
          </el-card>
        </el-col>

        <!-- 事件概览 -->
        <el-col :span="8">
          <el-card shadow="never" class="side-card">
            <template #header><span style="font-weight:600">事件窗（{{ analysis.events.length }}）</span></template>
            <div v-for="ev in analysis.events" :key="ev.no" class="ev-item">
              <el-tag size="small" type="info">#{{ ev.no }}</el-tag>
              <span class="ev-label">{{ ev.label }}</span>
              <div class="ev-time">{{ ev.start.slice(5, 16) }} ~ {{ ev.end.slice(5, 16) }}</div>
            </div>
          </el-card>
        </el-col>
      </el-row>

      <!-- LLM 综合判断 -->
      <el-card shadow="never" class="answer-card">
        <template #header>
          <div style="display:flex;align-items:center;gap:8px">
            <span style="font-weight:600">综合根因分析结论</span>
            <el-tag :type="analysis.source === 'llm' ? 'success' : 'warning'" size="small">
              {{ analysis.source === 'llm' ? 'LLM 生成' : '规则库兜底（LLM 不可用）' }}
            </el-tag>
          </div>
        </template>
        <div class="markdown-body" v-html="answerHtml" />
      </el-card>
    </template>
  </div>
</template>

<style scoped>
.page-anomaly-rc { display: flex; flex-direction: column; gap: 14px; padding-bottom: 24px; }
.toolbar { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.meta { font-size: 12px; color: #909399; }
.side-card { border-radius: 8px; }
.side-card :deep(.el-card__body) { max-height: 460px; overflow-y: auto; }
.rule-item, .wiki-item, .ev-item { padding: 8px 0; border-bottom: 1px solid #f2f3f5; }
.rule-item:last-child, .wiki-item:last-child, .ev-item:last-child { border-bottom: none; }
.rule-head { display: flex; align-items: center; gap: 6px; }
.rule-name { font-size: 13px; font-weight: 600; color: #303133; flex: 1; }
.rule-conf { font-size: 12px; color: #e6a23c; }
.rule-text { font-size: 12px; color: #909399; margin-top: 4px; }
.rule-conc { font-size: 12px; color: #606266; margin-top: 2px; }
.wiki-title { font-size: 13px; font-weight: 600; color: #303133; }
.wiki-excerpt { font-size: 12px; color: #909399; margin-top: 4px; }
.ev-item { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.ev-label { font-size: 13px; color: #303133; }
.ev-time { font-size: 12px; color: #909399; }
.answer-card { border-radius: 8px; }
.markdown-body { font-size: 13px; line-height: 1.7; }
.markdown-body :deep(h2) { font-size: 16px; margin: 16px 0 8px; }
.markdown-body :deep(h3) { font-size: 14px; margin: 12px 0 6px; }
.markdown-body :deep(ul), .markdown-body :deep(ol) { padding-left: 20px; }
</style>
