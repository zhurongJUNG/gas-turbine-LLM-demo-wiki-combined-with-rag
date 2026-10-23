// ============================================================
// API Service Layer — Axios-based HTTP client for backend APIs
// ============================================================

import axios from 'axios'
import type {
  RealtimeData,
  EfficiencyTrendResponse,
  AnalysisResponse,
  EfficiencyAnalysisResult,
  LossAnalysisResult,
  BenchmarkAnalysisResult,
  DecompositionResult,
  ChatRequest,
  ChatResponse,
  ChatSession,
  ChatSessionDetail,
  ScheduleTask,
  AddTaskRequest,
  ExecutionLog,
  WarningListResponse,
  WarningDetail,
  ParameterListResponse,
  BaselineListResponse,
  BenchmarkIndicatorListResponse,
  ModelListResponse,
  ModelTestResult,
  MaintenanceListResponse,
  ExpertRule,
  ExpertRuleListResponse,
  VectorKBSourceListResponse,
  VectorRetrieveResponse,
  VectorQAResponse,
  CausalGraph,
  WikiEntryListResponse,
  WikiEntry,
  WikiStatsResponse,
  WikiUploadResult,
  WikiQAResponse,
  RawFileInfo,
  WikiGraphData,
  WorkflowDefinition,
  NodeTypeDef,
  ExecutionResult,
  RootCauseAnalysisResult,
  SkillDefinition,
  SkillCreateRequest,
  SkillExecuteResult,
  SkillTypeOption,
  SkillFileInfo,
  SkillFileContent,
  ImportPreview,
  ImportColumnMapping,
  ImportJob,
  TimeRangeInfo,
  TimeSeriesQueryResponse,
  ParameterStat,
  ParameterTrendResponse,
  LoginRequest,
  LoginResponse,
  UserInfo,
  UserListResponse,
  UserCreateRequest,
  Organization,
  OrganizationTreeResponse,
  ChangePasswordRequest,
} from '../types'

export const http = axios.create({
  baseURL: '/api',
  timeout: 30000,
  headers: { 'Content-Type': 'application/json' },
})

// ---- 认证拦截器 ----

// 请求拦截器：注入 JWT token
http.interceptors.request.use((config) => {
  const token = localStorage.getItem('gas_turbine_token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// 响应拦截器：处理 401 → 跳转登录
http.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      localStorage.removeItem('gas_turbine_token')
      if (window.location.pathname !== '/login') {
        window.location.href = '/login'
      }
    }
    return Promise.reject(error)
  }
)

// ---- Monitoring ----

export async function toggleMockMode(forceMock: boolean | null): Promise<{ mock_active: boolean; override: boolean | null; message: string }> {
  const res = await http.post<{ mock_active: boolean; override: boolean | null; message: string }>('/monitoring/mock-toggle', {
    force_mock: forceMock,
  })
  return res.data
}

export async function getMockStatus(): Promise<{ mock_active: boolean; override: boolean | null }> {
  const res = await http.get<{ mock_active: boolean; override: boolean | null }>('/monitoring/mock-status')
  return res.data
}

export async function getRealtimeData(): Promise<RealtimeData> {
  const res = await http.get<RealtimeData>('/monitoring/realtime')
  return res.data
}

export async function getEfficiencyTrend(days = 7): Promise<EfficiencyTrendResponse> {
  const res = await http.get<EfficiencyTrendResponse>('/monitoring/efficiency-trend', {
    params: { days },
  })
  return res.data
}

// ---- Analysis ----

export async function runEfficiencyAnalysis(): Promise<AnalysisResponse<EfficiencyAnalysisResult>> {
  const res = await http.post<AnalysisResponse<EfficiencyAnalysisResult>>('/analysis/efficiency')
  return res.data
}

export async function runLossAnalysis(aggregation: string = 'raw', mode: string = 'coal'): Promise<AnalysisResponse<LossAnalysisResult>> {
  const res = await http.post<AnalysisResponse<LossAnalysisResult>>('/analysis/loss', { aggregation, mode })
  return res.data
}

export async function runBenchmarkAnalysis(): Promise<AnalysisResponse<BenchmarkAnalysisResult>> {
  const res = await http.post<AnalysisResponse<BenchmarkAnalysisResult>>('/analysis/benchmark')
  return res.data
}

export async function runDecomposition(mode: string = 'coal', aggregation: string = 'raw'): Promise<DecompositionResult> {
  const res = await http.post<DecompositionResult>('/analysis/decomposition', { mode, aggregation })
  return res.data
}

// 历史偏差分解分析（直接调用 loss_analysis_tool）
export async function runHistoricalLossAnalysis(params: {
  start: string
  end: string
  unit_id?: string
  aggregation?: string
  mode?: string
}): Promise<{ tool: string; result: any; error?: string }> {
  const res = await http.post<{ tool: string; result: any; error?: string }>(
    '/analysis/historical-loss',
    {
      start: params.start,
      end: params.end,
      unit_id: params.unit_id || 'GT-01',
      aggregation: params.aggregation || '1h',
      mode: params.mode || 'coal',
    },
    // 有负荷率时三区间分区需逐点查询，大数据量耗时，放宽超时
    { timeout: 90000 },
  )
  return res.data
}

// 数据问答：后端综合 耗差分析 + 统计摘要 + 知识库 三源，由 LLM 作答
export async function askAnalysis(params: {
  message: string
  start: string
  end: string
  unit_id?: string
  stats?: any[]
}): Promise<{ answer: string; loss_summary: any }> {
  const res = await http.post<{ answer: string; loss_summary: any }>(
    '/analysis/qa',
    {
      message: params.message,
      start: params.start,
      end: params.end,
      unit_id: params.unit_id || 'GT-01',
      stats: params.stats || [],
    },
    // 后端需执行 耗差分析 + 知识库检索 + LLM 生成，耗时远超默认 30s（与 sendMessage/wikiQA 对齐）
    { timeout: 180000 },
  )
  return res.data
}

// 数据问答历史持久化（全局单一列表）
export async function getQaHistory(): Promise<{ messages: Array<{ id: number; role: string; content: string; created_at: string }> }> {
  const res = await http.get<{ messages: Array<{ id: number; role: string; content: string; created_at: string }> }>('/analysis/qa/history')
  return res.data
}

export async function clearQaHistory(): Promise<{ success: boolean }> {
  const res = await http.delete<{ success: boolean }>('/analysis/qa/history')
  return res.data
}

export async function runRootCause(query?: string): Promise<RootCauseAnalysisResult> {
  const res = await http.post<RootCauseAnalysisResult>('/analysis/root-cause', query ? { query } : undefined)
  return res.data
}

// ---- Chat ----

export async function sendMessage(payload: ChatRequest & { skill_hint?: string }): Promise<ChatResponse> {
  const res = await http.post<ChatResponse>('/chat/message', payload, { timeout: 180000 })
  return res.data
}

// ---- Chat Sessions ----

export async function getChatSessions(): Promise<{ sessions: ChatSession[]; total: number }> {
  const res = await http.get<{ sessions: ChatSession[]; total: number }>('/chat/sessions')
  return res.data
}

export async function createChatSession(): Promise<ChatSessionDetail> {
  const res = await http.post<ChatSessionDetail>('/chat/sessions')
  return res.data
}

export async function getChatSession(id: string): Promise<ChatSessionDetail> {
  const res = await http.get<ChatSessionDetail>(`/chat/sessions/${encodeURIComponent(id)}`)
  return res.data
}

export async function deleteChatSession(id: string): Promise<{ success: boolean }> {
  const res = await http.delete<{ success: boolean }>(`/chat/sessions/${encodeURIComponent(id)}`)
  return res.data
}

/** Build a WebSocket URL for the chat stream. Caller is responsible for opening/closing. */
export function buildChatWsUrl(): string {
  const proto = location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${proto}//${location.host}/api/chat/ws`
}

// ---- Schedule ----

export async function getScheduleTasks(): Promise<ScheduleTask[]> {
  const res = await http.get<ScheduleTask[]>('/schedule/tasks')
  return res.data
}

export async function addScheduleTask(payload: AddTaskRequest): Promise<{ success: boolean }> {
  const res = await http.post<{ success: boolean }>('/schedule/tasks', payload)
  return res.data
}

export async function removeScheduleTask(taskType: string): Promise<{ success: boolean }> {
  const res = await http.delete<{ success: boolean }>(`/schedule/tasks/${encodeURIComponent(taskType)}`)
  return res.data
}

export async function triggerNow(payload: { task_type: string }): Promise<unknown> {
  const res = await http.post('/schedule/trigger', payload)
  return res.data
}

export async function getExecutionLogs(limit = 20): Promise<ExecutionLog[]> {
  const res = await http.get<ExecutionLog[]>('/schedule/logs', { params: { limit } })
  return res.data
}

// ---- Warning ----

export interface WarningCenterItem {
  id: string
  source: string
  source_label: string
  category: string
  title: string
  detail: string
  level: 'high' | 'medium' | 'low'
  time: string
  status: 'active' | 'resolved'
  target: string
  link: string
}

export interface WarningCenterResponse {
  generated_at: string
  total: number
  active_total: number
  by_source: { key: string; label: string; category: string; count: number; available: boolean }[]
  items: WarningCenterItem[]
  server_now: number
}

export async function getWarningCenter(): Promise<WarningCenterResponse> {
  const res = await http.get<WarningCenterResponse>('/warning/center')
  return res.data
}

export async function getWarnings(status?: string): Promise<WarningListResponse> {
  const res = await http.get<WarningListResponse>('/warning/list', {
    params: status ? { status } : undefined,
  })
  return res.data
}

export async function getWarningDetail(warningId: string): Promise<WarningDetail> {
  const res = await http.get<WarningDetail>(`/warning/${encodeURIComponent(warningId)}`)
  return res.data
}

// ---- Dictionary ----

export async function getParameters(): Promise<ParameterListResponse> {
  const res = await http.get<ParameterListResponse>('/dictionary/parameters')
  return res.data
}

export async function getImportTimeFormats(): Promise<{ presets: { key: string; format: string; example: string }[] }> {
  const res = await http.get('/data-import/time-formats')
  return res.data
}

export async function createParameter(data: {
  name: string; unit: string; subsystem?: string; location?: string;
  normal_min?: number; normal_max?: number; source?: string; update_freq?: string;
}): Promise<{ success: boolean; id: string; message: string }> {
  const res = await http.post('/dictionary/parameters', data)
  return res.data
}

export async function updateParameter(id: string, data: Record<string, unknown>): Promise<{ success: boolean }> {
  const res = await http.put(`/dictionary/parameters/${encodeURIComponent(id)}`, data)
  return res.data
}

export async function deleteParameter(id: string): Promise<{ success: boolean }> {
  const res = await http.delete(`/dictionary/parameters/${encodeURIComponent(id)}`)
  return res.data
}

// ---- Parameter XLSX Template / Import / Export ----

/** 下载参数字典 XLSX 模板 */
export function downloadParameterTemplateUrl(): string {
  return '/api/dictionary/parameters/template'
}

export async function downloadParameterTemplate(): Promise<void> {
  const res = await http.get('/dictionary/parameters/template', { responseType: 'blob' })
  _triggerBlobDownload(res.data, '数据字典模板.xlsx')
}

/** 上传 XLSX 批量导入参数 */
export async function importParameters(file: File): Promise<{
  success: boolean; imported: number; skipped: number; errors: string[]
}> {
  const form = new FormData()
  form.append('file', file)
  const res = await http.post('/dictionary/parameters/import', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 60000,
  })
  return res.data
}

/** 导出当前所有参数为 XLSX */
export async function exportParameters(): Promise<void> {
  const res = await http.get('/dictionary/parameters/export', { responseType: 'blob' })
  _triggerBlobDownload(res.data, '数据字典导出.xlsx')
}

/** 触发浏览器下载 Blob */
function _triggerBlobDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
}

export async function getBaselines(): Promise<BaselineListResponse> {
  const res = await http.get<BaselineListResponse>('/dictionary/baselines')
  return res.data
}

export async function getBenchmarkIndicators(): Promise<BenchmarkIndicatorListResponse> {
  const res = await http.get<BenchmarkIndicatorListResponse>('/dictionary/benchmark-indicators')
  return res.data
}

// ---- Loss Variable Config (耗差分析损失项配置) ----

export interface LossVariableItem {
  id: number
  param_key: string
  name: string
  unit: string
  baseline: number
  best: number
  sort_order: number
}

export async function getLossVariables(): Promise<{ variables: LossVariableItem[]; total: number }> {
  const res = await http.get<{ variables: LossVariableItem[]; total: number }>('/dictionary/loss-variables')
  return res.data
}

export async function createLossVariable(data: {
  param_key: string; name: string; unit: string; baseline: number; best: number;
}): Promise<{ success: boolean; id: number; variable: LossVariableItem }> {
  const res = await http.post<{ success: boolean; id: number; variable: LossVariableItem }>('/dictionary/loss-variables', data)
  return res.data
}

export async function updateLossVariable(id: number, data: {
  param_key?: string; name?: string; unit?: string; baseline?: number; best?: number; sort_order?: number;
}): Promise<{ success: boolean; variable: LossVariableItem }> {
  const res = await http.put<{ success: boolean; variable: LossVariableItem }>(`/dictionary/loss-variables/${id}`, data)
  return res.data
}

export async function deleteLossVariable(id: number): Promise<{ success: boolean }> {
  const res = await http.delete<{ success: boolean }>(`/dictionary/loss-variables/${id}`)
  return res.data
}

// ---- Waterfall Config (瀑布图配置) ----

export async function getWaterfallConfig(): Promise<{ total_key: string; subsystem_keys: string[] }> {
  const res = await http.get<{ total_key: string; subsystem_keys: string[] }>('/dictionary/waterfall-config')
  return res.data
}

export async function saveWaterfallConfig(data: {
  total_key: string; subsystem_keys: string[];
}): Promise<{ success: boolean }> {
  const res = await http.put<{ success: boolean }>('/dictionary/waterfall-config', data)
  return res.data
}

// ---- Knowledge ----

export async function getModels(): Promise<ModelListResponse> {
  const res = await http.get<ModelListResponse>('/knowledge/models')
  return res.data
}

export async function getMaintenanceKnowledge(category?: string): Promise<MaintenanceListResponse> {
  const res = await http.get<MaintenanceListResponse>('/knowledge/knowledge/maintenance', {
    params: category ? { category } : undefined,
  })
  return res.data
}

export async function getExpertRules(): Promise<ExpertRuleListResponse> {
  const res = await http.get<ExpertRuleListResponse>('/knowledge/knowledge/rules')
  return res.data
}

export interface ExpertRulePayload {
  id: string
  name: string
  condition: string
  conclusion: string
  confidence: number
  severity: string
  related_params: string[]
  recommended_actions: string
  symptom_tag: string
  subsystem_tag: string
  root_cause_tag: string
  trigger_rule_id: string
}

export async function createExpertRule(data: ExpertRulePayload): Promise<ExpertRule> {
  const res = await http.post<ExpertRule>('/knowledge/knowledge/rules', data)
  return res.data
}

export async function updateExpertRule(id: string, data: ExpertRulePayload): Promise<ExpertRule> {
  const res = await http.put<ExpertRule>(`/knowledge/knowledge/rules/${id}`, data)
  return res.data
}

export async function deleteExpertRule(id: string): Promise<{ success: boolean }> {
  const res = await http.delete(`/knowledge/knowledge/rules/${id}`)
  return res.data
}

export async function getCausalGraph(): Promise<CausalGraph> {
  const res = await http.get<CausalGraph>('/knowledge/knowledge/causal-graph')
  return res.data
}

export async function testModelConnection(modelId: string): Promise<ModelTestResult> {
  const res = await http.post<ModelTestResult>(`/knowledge/models/${encodeURIComponent(modelId)}/test`)
  return res.data
}

export async function getVectorKBSources(): Promise<VectorKBSourceListResponse> {
  const res = await http.get<VectorKBSourceListResponse>('/knowledge/knowledge/vector-sources')
  return res.data
}

export async function addVectorKBSource(payload: {
  name: string
  retrieve_url: string
  ocr_url?: string
  minio_url?: string
  minio_bucket?: string
  default_final_top_k?: number
  default_hyde_mode?: boolean
  default_query_decomposition_mode?: boolean
}): Promise<{ success: boolean; id: string; message: string }> {
  const res = await http.post('/knowledge/knowledge/vector-sources', payload)
  return res.data
}

export async function deleteVectorKBSource(sourceId: string): Promise<{ success: boolean; message: string }> {
  const res = await http.delete(`/knowledge/knowledge/vector-sources/${encodeURIComponent(sourceId)}`)
  return res.data
}

export async function testVectorKBConnection(sourceId: string): Promise<ModelTestResult> {
  const res = await http.post<ModelTestResult>(`/knowledge/knowledge/vector-sources/${encodeURIComponent(sourceId)}/test`)
  return res.data
}

export async function vectorRetrieve(sourceId: string, params: {
  query: string
  tags?: string
  final_top_k?: number
  hyde_mode?: boolean
  query_decomposition_mode?: boolean
  doc_sources?: string
}): Promise<VectorRetrieveResponse> {
  const res = await http.post<VectorRetrieveResponse>(
    `/knowledge/knowledge/vector-sources/${encodeURIComponent(sourceId)}/retrieve`,
    params,
    { timeout: 60000 },
  )
  return res.data
}

export async function vectorQA(sourceId: string, query: string): Promise<VectorQAResponse> {
  const res = await http.post<VectorQAResponse>(
    `/knowledge/knowledge/vector-sources/${encodeURIComponent(sourceId)}/qa`,
    { query },
    { timeout: 180000 },
  )
  return res.data
}

// ---- Wiki 技术知识库 ----

export async function getWikiEntries(params?: {
  type?: string; category?: string; tag?: string; search?: string
  page?: number; page_size?: number
}): Promise<WikiEntryListResponse> {
  const res = await http.get<WikiEntryListResponse>('/knowledge/knowledge/wiki/entries', { params })
  return res.data
}

export async function getWikiEntry(entryId: string): Promise<WikiEntry> {
  const res = await http.get<WikiEntry>(`/knowledge/knowledge/wiki/entries/${encodeURIComponent(entryId)}`)
  return res.data
}

export async function updateWikiEntry(entryId: string, data: Partial<WikiEntry>): Promise<{ success: boolean }> {
  const res = await http.put<{ success: boolean }>(`/knowledge/knowledge/wiki/entries/${encodeURIComponent(entryId)}`, data)
  return res.data
}

export async function deleteWikiEntry(entryId: string): Promise<{ success: boolean }> {
  const res = await http.delete<{ success: boolean }>(`/knowledge/knowledge/wiki/entries/${encodeURIComponent(entryId)}`)
  return res.data
}

export async function uploadWikiDocument(file: File, autoGenerate = true): Promise<WikiUploadResult> {
  const form = new FormData()
  form.append('file', file)
  form.append('auto_generate', String(autoGenerate))
  const res = await http.post<WikiUploadResult>('/knowledge/knowledge/wiki/upload', form, {
    timeout: 300000,
    headers: { 'Content-Type': 'multipart/form-data' },
  })
  return res.data
}

export async function getWikiCategories(): Promise<string[]> {
  const res = await http.get<{ categories: string[] }>('/knowledge/knowledge/wiki/categories')
  return res.data.categories
}

export async function getWikiTags(): Promise<string[]> {
  const res = await http.get<{ tags: string[] }>('/knowledge/knowledge/wiki/tags')
  return res.data.tags
}

export async function getWikiStats(): Promise<WikiStatsResponse> {
  const res = await http.get<WikiStatsResponse>('/knowledge/knowledge/wiki/stats')
  return res.data
}

export async function wikiQA(query: string): Promise<WikiQAResponse> {
  // Wiki QA 需要 LLM 检索+生成，耗时较长
  const res = await http.post<WikiQAResponse>('/knowledge/knowledge/wiki/qa', { query }, { timeout: 180000 })
  return res.data
}

export async function rebuildWikiIndex(): Promise<{ success: boolean }> {
  const res = await http.post<{ success: boolean }>('/knowledge/knowledge/wiki/rebuild-index')
  return res.data
}

export async function getWikiRawFiles(): Promise<{ files: RawFileInfo[]; total: number }> {
  const res = await http.get<{ files: RawFileInfo[]; total: number }>('/knowledge/knowledge/wiki/raw-files')
  return res.data
}

export async function getWikiRawFile(filename: string): Promise<{ filename: string; content: string; type: string }> {
  const res = await http.get<{ filename: string; content: string; type: string }>(`/knowledge/knowledge/wiki/raw-files/${encodeURIComponent(filename)}`)
  return res.data
}

export async function getWikiGraph(): Promise<WikiGraphData> {
  const res = await http.get<WikiGraphData>('/knowledge/knowledge/wiki/graph')
  return res.data
}

export async function getWikiIndexContent(): Promise<string> {
  const res = await http.get<{ content: string }>('/knowledge/knowledge/wiki/index')
  return res.data.content
}

export async function getWikiLogContent(): Promise<string> {
  const res = await http.get<{ content: string }>('/knowledge/knowledge/wiki/log')
  return res.data.content
}

// ---- Workflow ----

export async function getWorkflows(): Promise<WorkflowDefinition[]> {
  const res = await http.get<WorkflowDefinition[]>('/workflow/list')
  return res.data
}

export async function getWorkflow(id: string): Promise<WorkflowDefinition> {
  const res = await http.get<WorkflowDefinition>(`/workflow/${encodeURIComponent(id)}`)
  return res.data
}

export async function saveWorkflow(data: WorkflowDefinition): Promise<{ success: boolean; id: string }> {
  const res = await http.post<{ success: boolean; id: string }>('/workflow', data)
  return res.data
}

export async function deleteWorkflow(id: string): Promise<{ success: boolean }> {
  const res = await http.delete<{ success: boolean }>(`/workflow/${encodeURIComponent(id)}`)
  return res.data
}

export async function getWorkflowTemplates(): Promise<WorkflowDefinition[]> {
  const res = await http.get<WorkflowDefinition[]>('/workflow/templates')
  return res.data
}

export async function getWorkflowNodeTypes(): Promise<NodeTypeDef[]> {
  const res = await http.get<NodeTypeDef[]>('/workflow/node-types')
  return res.data
}

export async function executeWorkflow(id: string, userInput: string): Promise<ExecutionResult> {
  const res = await http.post<ExecutionResult>(`/workflow/${encodeURIComponent(id)}/execute`, {
    user_input: userInput,
  })
  return res.data
}

// ---- Skills ----

export async function getSkills(): Promise<SkillDefinition[]> {
  const res = await http.get<SkillDefinition[]>('/skills/list')
  return res.data
}

export async function getSkill(name: string): Promise<SkillDefinition> {
  const res = await http.get<SkillDefinition>(`/skills/${encodeURIComponent(name)}`)
  return res.data
}

export async function getSkillTypes(): Promise<{ types: SkillTypeOption[] }> {
  const res = await http.get<{ types: SkillTypeOption[] }>('/skills/types')
  return res.data
}

export async function createSkill(data: SkillCreateRequest): Promise<{ success: boolean; name: string }> {
  const res = await http.post<{ success: boolean; name: string }>('/skills', data)
  return res.data
}

export async function updateSkill(name: string, data: Partial<SkillDefinition>): Promise<{ success: boolean }> {
  const res = await http.put<{ success: boolean }>(`/skills/${encodeURIComponent(name)}`, data)
  return res.data
}

export async function deleteSkill(name: string): Promise<{ success: boolean }> {
  const res = await http.delete<{ success: boolean }>(`/skills/${encodeURIComponent(name)}`)
  return res.data
}

export async function executeSkill(name: string, args: Record<string, unknown> = {}): Promise<SkillExecuteResult> {
  const res = await http.post<SkillExecuteResult>(`/skills/${encodeURIComponent(name)}/execute`, { args })
  return res.data
}

export async function getSkillReferences(name: string): Promise<{ skill: string; files: string[]; total: number }> {
  const res = await http.get<{ skill: string; files: string[]; total: number }>(`/skills/${encodeURIComponent(name)}/references`)
  return res.data
}

export async function reloadSkills(): Promise<{ success: boolean; count: number }> {
  const res = await http.post<{ success: boolean; count: number }>('/skills/reload')
  return res.data
}

// ---- Skills: ZIP Import/Export ----

export async function importSkillZip(file: File): Promise<{ success: boolean; name: string; type: string; description: string }> {
  const form = new FormData()
  form.append('file', file)
  const res = await http.post<{ success: boolean; name: string; type: string; description: string }>(
    '/skills/import', form,
    { headers: { 'Content-Type': 'multipart/form-data' }, timeout: 60000 },
  )
  return res.data
}

export function exportSkillUrl(name: string): string {
  return `/api/skills/${encodeURIComponent(name)}/export`
}

// ---- Skills: File Browser/Editor ----

export async function listSkillFiles(name: string): Promise<{ skill: string; files: SkillFileInfo[]; total: number }> {
  const res = await http.get<{ skill: string; files: SkillFileInfo[]; total: number }>(`/skills/${encodeURIComponent(name)}/files`)
  return res.data
}

export async function readSkillFile(name: string, filePath: string): Promise<SkillFileContent> {
  const res = await http.get<SkillFileContent>(`/skills/${encodeURIComponent(name)}/files/${encodeURIComponent(filePath)}`)
  return res.data
}

export async function writeSkillFile(name: string, filePath: string, content: string): Promise<{ success: boolean; path: string }> {
  const res = await http.put<{ success: boolean; path: string }>(
    `/skills/${encodeURIComponent(name)}/files/${encodeURIComponent(filePath)}`,
    { content },
  )
  return res.data
}

// ---- Data Import ----

export async function uploadDataFile(file: File): Promise<ImportPreview> {
  const form = new FormData()
  form.append('file', file)
  const res = await http.post<ImportPreview>('/data-import/upload', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 120000,
  })
  return res.data
}

export async function executeImport(jobId: number, mapping: ImportColumnMapping): Promise<{ job_id: number; status: string; imported_rows?: number; error_message?: string }> {
  const res = await http.post(`/data-import/${jobId}/execute`, mapping, { timeout: 300000 })
  return res.data
}

export async function getImportJobStatus(jobId: number): Promise<ImportJob> {
  const res = await http.get<ImportJob>(`/data-import/${jobId}/status`)
  return res.data
}

export async function getImportJobs(): Promise<{ jobs: ImportJob[]; total: number }> {
  const res = await http.get<{ jobs: ImportJob[]; total: number }>('/data-import/jobs')
  return res.data
}

export async function deleteImportJob(jobId: number): Promise<{ success: boolean; message: string }> {
  const res = await http.delete(`/data-import/${jobId}`)
  return res.data
}

export async function getImportJobPreview(jobId: number): Promise<ImportPreview> {
  const res = await http.get<ImportPreview>(`/data-import/${jobId}/preview`)
  return res.data
}

// ---- 模型管理（PRD v2.0 八.1：LLM 多模型接入 + ML 算法纳管，admin） ----

export interface LlmModelEntry {
  id: string
  name: string
  base_url: string
  api_key: string            // 掩码回显
  has_key: boolean
  model_name: string
  temperature: number
  max_tokens: number
  timeout: number
  thinking_disabled: boolean
  enabled: boolean
  remark: string
  created_at?: string
  updated_at?: string
  last_check?: string
  status?: string
}

export interface LlmModelListResponse {
  models: LlmModelEntry[]
  total: number
  default_model_id: string | null
  scenario_routes: Record<string, string>
  scenarios: { key: string; label: string }[]
  fallback: { base_url: string; model_name: string; source: string }
}

export interface LlmModelPayload {
  name: string
  base_url: string
  api_key: string
  model_name: string
  temperature: number
  max_tokens: number
  timeout: number
  thinking_disabled: boolean
  enabled: boolean
  remark: string
}

export async function getLlmModels(): Promise<LlmModelListResponse> {
  const res = await http.get<LlmModelListResponse>('/models/llm-models')
  return res.data
}

export async function createLlmModel(data: LlmModelPayload): Promise<LlmModelEntry> {
  const res = await http.post<LlmModelEntry>('/models/llm-models', data)
  return res.data
}

export async function updateLlmModel(id: string, data: LlmModelPayload): Promise<LlmModelEntry> {
  const res = await http.put<LlmModelEntry>(`/models/llm-models/${id}`, data)
  return res.data
}

export async function deleteLlmModel(id: string): Promise<{ success: boolean }> {
  const res = await http.delete(`/models/llm-models/${id}`)
  return res.data
}

export async function testLlmModel(id: string): Promise<{ success: boolean; latency_ms?: number; error?: string; reply_preview?: string }> {
  const res = await http.post(`/models/llm-models/${id}/test`, {}, { timeout: 70000 })
  return res.data
}

export async function setLlmRouting(data: {
  default_model_id?: string | null
  scenario_routes?: Record<string, string>
}): Promise<{ default_model_id: string | null; scenario_routes: Record<string, string> }> {
  const res = await http.put('/models/llm-models-routing', data)
  return res.data
}

export interface MlModelEntry {
  id: string
  name: string
  model_type: string
  target: string
  version: string
  status: 'enabled' | 'disabled'
  file_path: string
  description: string
  created_at?: string
  updated_at?: string
}

export interface MlModelListResponse {
  models: MlModelEntry[]
  total: number
  type_options: { key: string; label: string }[]
}

export interface MlModelPayload {
  name: string
  model_type: string
  target: string
  version: string
  status: string
  file_path: string
  description: string
}

export async function getMlModels(): Promise<MlModelListResponse> {
  const res = await http.get<MlModelListResponse>('/models/ml-models')
  return res.data
}

export async function createMlModel(data: MlModelPayload): Promise<MlModelEntry> {
  const res = await http.post<MlModelEntry>('/models/ml-models', data)
  return res.data
}

export async function updateMlModel(id: string, data: MlModelPayload): Promise<MlModelEntry> {
  const res = await http.put<MlModelEntry>(`/models/ml-models/${id}`, data)
  return res.data
}

export async function deleteMlModel(id: string): Promise<{ success: boolean }> {
  const res = await http.delete(`/models/ml-models/${id}`)
  return res.data
}

// ---- 运行诊断（PRD v2.0 四：数据集 / 异动检测 / 事件告警 / 异动根因分析） ----

export interface DiagnosisDataset { name: string; kind: 'demo' | 'upload'; size_mb: number }

export interface DiagnosisAlert {
  alert_id: string
  type: string
  type_label: string
  tag: string
  tag_name: string
  start_time: string
  end_time: string
  duration_min: number
  n_samples: number
  severity: 'critical' | 'warning' | 'info'
  metrics: Record<string, unknown>
  detail: Record<string, unknown>
  related_alert_ids: string[]
}

export interface DiagnosisEvent {
  no: number
  label: string
  start: string
  end: string
  alert_ids: string[]
  load_sync: boolean
}

export interface DiagnosisTagMeta {
  tag: string
  name: string
  n_samples: number
  anomaly_count: number
  rmse: number | null
  has_alert: boolean
  ref?: boolean
}

export interface DiagnosisSummary {
  result_id: string
  file: string
  rows: number
  date_range: string[]
  phase_counts: Record<string, number>
  win_size: number
  tags: DiagnosisTagMeta[]
  alerts: DiagnosisAlert[]
  alert_total: number
  events: DiagnosisEvent[]
  business: { sensor_limit_n: number; control_limit_n: number; dead_point_n: number }
}

export interface DiagnosisSeries {
  tag: string
  name: string
  dates: string[]
  n_samples: number
  anomaly_count: number
  is_ref: boolean
  actual: (number | null)[]
  pred: (number | null)[]
  residual: (number | null)[]
  anomaly: number[]
  lower?: (number | null)[]
  upper?: (number | null)[]
}

export async function getDiagnosisDatasets(): Promise<{ datasets: DiagnosisDataset[] }> {
  const res = await http.get('/diagnosis/datasets')
  return res.data
}

export async function uploadDiagnosisDataset(file: File): Promise<{ success: boolean; name: string }> {
  const form = new FormData()
  form.append('file', file)
  const res = await http.post('/diagnosis/datasets/upload', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 300000,
  })
  return res.data
}

export async function deleteDiagnosisDataset(name: string): Promise<{ success: boolean }> {
  const res = await http.delete(`/diagnosis/datasets/${encodeURIComponent(name)}`)
  return res.data
}

export async function startDiagnosisAnalysis(payload: {
  mode: 'dataset' | 'realtime'
  file_name?: string
  model_id?: string
  unit_id?: string
  start?: string
  end?: string
  tag_mapping?: Record<string, string>
}): Promise<{ job_id: string }> {
  const res = await http.post('/diagnosis/analyze', payload, { timeout: 60000 })
  return res.data
}

// ---- 运行诊断：算法选择与实时数据字段匹配 ----

export interface DiagnosisModel {
  mid: string
  name: string
  model_type: string
  type_label: string
  version: string
  status: string
  registered: boolean
  target: string
  description: string
}

export interface DiagnosisRealtimeTag {
  key: string
  name: string
  points: number
  first: string
  last: string
}

export interface DiagnosisField {
  tag: string
  name: string
  match: { key: string; name: string; points: number } | null
}

export async function getDiagnosisModels(): Promise<{ models: DiagnosisModel[] }> {
  const res = await http.get<{ models: DiagnosisModel[] }>('/diagnosis/models')
  return res.data
}

export async function getDiagnosisModelFields(mid: string, unitId: string): Promise<{
  model_id: string
  unit_id: string
  required: DiagnosisField[]
  realtime_tags: DiagnosisRealtimeTag[]
}> {
  const res = await http.get(`/diagnosis/models/${encodeURIComponent(mid)}/fields`, {
    params: { unit_id: unitId },
  })
  return res.data
}

export async function getDiagnosisJob(jobId: string): Promise<{
  job_id: string; status: string; stage: string; progress: number; result_id: string | null; error: string | null
}> {
  const res = await http.get(`/diagnosis/jobs/${jobId}`)
  return res.data
}

export async function getLatestDiagnosis(): Promise<{ summary: DiagnosisSummary | null }> {
  const res = await http.get('/diagnosis/latest')
  return res.data
}

export async function getDiagnosisSummary(resultId: string): Promise<DiagnosisSummary> {
  const res = await http.get(`/diagnosis/results/${resultId}/summary`)
  return res.data
}

export async function getDiagnosisSeries(resultId: string, tag: string): Promise<DiagnosisSeries> {
  const res = await http.get(`/diagnosis/results/${resultId}/series`, { params: { tag }, timeout: 120000 })
  return res.data
}

export interface DiagnosisLlmAnalysis {
  source: 'llm' | 'fallback'
  rules_hit: { id: string; name: string; condition: string; conclusion: string; confidence: number; recommended_actions: string }[]
  wiki_entries: { title: string; id: string; excerpt: string }[]
  events: DiagnosisEvent[]
  answer: string
  elapsed_ms: number
}

export async function runDiagnosisLlmAnalysis(
  resultId: string,
  focusTags: string[] = [],
): Promise<DiagnosisLlmAnalysis> {
  const res = await http.post(`/diagnosis/results/${resultId}/llm-analysis`,
    { focus_tags: focusTags }, { timeout: 360000 })
  return res.data
}

export function diagnosisReportUrl(resultId: string): string {
  return `/api/diagnosis/results/${resultId}/report`
}

// ---- Auth ----

export async function login(data: LoginRequest): Promise<LoginResponse> {
  const res = await http.post<LoginResponse>('/auth/login', data)
  return res.data
}

export async function getMe(): Promise<UserInfo> {
  const res = await http.get<UserInfo>('/auth/me')
  return res.data
}

export async function changePassword(data: ChangePasswordRequest): Promise<{ success: boolean; message: string }> {
  const res = await http.put('/auth/me/password', data)
  return res.data
}

// ---- User Management (admin) ----

export async function getUsers(params?: { page?: number; page_size?: number; search?: string; role?: string }): Promise<UserListResponse> {
  const res = await http.get<UserListResponse>('/users', { params })
  return res.data
}

export async function createUser(data: UserCreateRequest): Promise<{ success: boolean; id: number; message: string }> {
  const res = await http.post('/users', data)
  return res.data
}

export async function updateUser(userId: number, data: Record<string, unknown>): Promise<{ success: boolean }> {
  const res = await http.put(`/users/${userId}`, data)
  return res.data
}

export async function deleteUser(userId: number): Promise<{ success: boolean }> {
  const res = await http.delete(`/users/${userId}`)
  return res.data
}

export async function resetUserPassword(userId: number, newPassword: string): Promise<{ success: boolean }> {
  const res = await http.put(`/users/${userId}/password`, { new_password: newPassword })
  return res.data
}

export async function updateUserRole(userId: number, role: string): Promise<{ success: boolean }> {
  const res = await http.put(`/users/${userId}/role`, { role })
  return res.data
}

// ---- Organization Management (admin) ----

export async function getOrgTree(): Promise<OrganizationTreeResponse> {
  const res = await http.get<OrganizationTreeResponse>('/organizations')
  return res.data
}

export async function getOrgFlat(): Promise<{ organizations: Organization[] }> {
  const res = await http.get('/organizations/flat')
  return res.data
}

export async function createOrg(data: { name: string; parent_id?: number | null; code?: string; description?: string }): Promise<{ success: boolean; id: number }> {
  const res = await http.post('/organizations', data)
  return res.data
}

export async function updateOrg(orgId: number, data: Record<string, unknown>): Promise<{ success: boolean }> {
  const res = await http.put(`/organizations/${orgId}`, data)
  return res.data
}

export async function deleteOrg(orgId: number): Promise<{ success: boolean }> {
  const res = await http.delete(`/organizations/${orgId}`)
  return res.data
}

// ---- Historical Data ----

export async function getTimeRange(unitId = 'GT-01'): Promise<TimeRangeInfo> {
  const res = await http.get<TimeRangeInfo>('/historical/range', { params: { unit_id: unitId } })
  return res.data
}

export async function queryTimeSeries(params: {
  parameter_keys: string[]
  start: string
  end: string
  unit_id?: string
  aggregation?: string
}): Promise<TimeSeriesQueryResponse> {
  const res = await http.get<TimeSeriesQueryResponse>('/historical/query', {
    params: {
      parameter_keys: params.parameter_keys.join(','),
      start: params.start,
      end: params.end,
      unit_id: params.unit_id || 'GT-01',
      aggregation: params.aggregation || 'raw',
    },
  })
  return res.data
}

export async function getParameterStats(params: {
  parameter_keys: string[]
  start: string
  end: string
  unit_id?: string
}): Promise<{ stats: ParameterStat[]; total: number }> {
  const res = await http.get<{ stats: ParameterStat[]; total: number }>('/historical/stats', {
    params: {
      parameter_keys: params.parameter_keys.join(','),
      start: params.start,
      end: params.end,
      unit_id: params.unit_id || 'GT-01',
    },
  })
  return res.data
}

export async function getParameterTrend(parameterKey: string, params: {
  start: string
  end: string
  unit_id?: string
  aggregation?: string
}): Promise<ParameterTrendResponse> {
  const res = await http.get<ParameterTrendResponse>(`/historical/parameters/${encodeURIComponent(parameterKey)}/trend`, {
    params: {
      start: params.start,
      end: params.end,
      unit_id: params.unit_id || 'GT-01',
      aggregation: params.aggregation || 'raw',
    },
  })
  return res.data
}

// ---- 统一接口资源管理 (admin) ----

export interface IntegrationApi {
  id: string
  name: string
  system: string
  method: string
  url: string
  auth_type: 'none' | 'bearer' | 'basic' | 'apikey'
  auth_token: string
  header_key: string
  headers: string
  body: string
  timeout: number
  description: string
  enabled: boolean
  created_at: string
  updated_at: string
}

export interface IntegrationApiPayload {
  name: string
  system: string
  method: string
  url: string
  auth_type: string
  auth_token: string
  header_key: string
  headers: string
  body: string
  timeout: number
  description: string
  enabled: boolean
}

export interface IntegrationLogEntry {
  id: string
  api_id: string
  api_name: string
  system: string
  method: string
  url: string
  request_headers: string
  request_body: string
  status_code: number | null
  ok: boolean
  elapsed_ms: number
  response_excerpt: string
  error: string
  source: string
  created_at: string
}

export interface IntegrationDebugResult {
  success: boolean
  status_code?: number
  elapsed_ms?: number
  content_type?: string
  response_headers?: Record<string, string>
  response_body?: string
  error?: string
}

export async function getIntegrationApis(): Promise<{ apis: IntegrationApi[] }> {
  const res = await http.get<{ apis: IntegrationApi[] }>('/integration/apis')
  return res.data
}

export async function createIntegrationApi(data: IntegrationApiPayload): Promise<IntegrationApi> {
  const res = await http.post<IntegrationApi>('/integration/apis', data)
  return res.data
}

export async function updateIntegrationApi(id: string, data: IntegrationApiPayload): Promise<IntegrationApi> {
  const res = await http.put<IntegrationApi>(`/integration/apis/${id}`, data)
  return res.data
}

export async function deleteIntegrationApi(id: string): Promise<{ success: boolean }> {
  const res = await http.delete(`/integration/apis/${id}`)
  return res.data
}

export async function testIntegrationApi(
  id: string,
  overrides: { headers?: string; body?: string },
): Promise<IntegrationDebugResult> {
  const res = await http.post<IntegrationDebugResult>(`/integration/apis/${id}/test`, overrides, { timeout: 130000 })
  return res.data
}

export async function getIntegrationLogs(params?: { api_id?: string; limit?: number; offset?: number }): Promise<{ total: number; logs: IntegrationLogEntry[] }> {
  const res = await http.get<{ total: number; logs: IntegrationLogEntry[] }>('/integration/logs', { params })
  return res.data
}

export async function clearIntegrationLogs(apiId?: string): Promise<{ success: boolean; removed: number }> {
  const res = await http.delete<{ success: boolean; removed: number }>('/integration/logs', { params: apiId ? { api_id: apiId } : {} })
  return res.data
}

// ---- 智能助手对话导出 ----

export async function exportChatDocx(
  messages: { role: string; content: string; citations?: { label: string; summary: string }[] }[],
  title: string,
): Promise<void> {
  const res = await http.post('/chat/export-docx', { messages, title }, { responseType: 'blob' })
  const safe = title.replace(/[\\/:*?"<>|]/g, '_')
  _triggerBlobDownload(res.data, `${safe}.docx`)
}
