// ============================================================
// TypeScript interfaces for the Gas Turbine Intelligent O&M System
// ============================================================

// ---- Realtime Monitoring ----

export interface RealtimeData {
  timestamp: string
  unit_id: string
  parameters: Record<string, number>
  status: string
  warnings: string[]
}

// ---- Efficiency Trend ----

export interface EfficiencyTrendData {
  '日期': string[]
  '热耗率_kJ/kWh': number[]
  '发电效率_%': number[]
  '厂用电率_%': number[]
  '综合厂用电率_%': number[]
}

export interface EfficiencyTrendResponse {
  data: EfficiencyTrendData
  period_days: number
}

// ---- Efficiency Analysis ----

export interface EfficiencyIndicator {
  value: number
  design: number
  unit: string
  best: number
}

export interface EfficiencyAnalysisResult {
  analysis_time: string
  unit_id: string
  indicators: Record<string, EfficiencyIndicator>
  scada: Record<string, number>
  suggestions: string[]
}

export interface AnalysisResponse<T = unknown> {
  tool: string
  result: T
}

// ---- Loss Analysis ----

// ---- Loss Analysis（基于系统上报的已算好 coalLossValue 做偏差分解）----

/** 耗差节点基础结构（总量 / 子系统 / 因素通用） */
export interface LossNode {
  name: string
  coalLossValue: number | null
  optimalLossValue: number | null
  value?: number | null
  referValue?: number | null
  /** 当前评估模式下的主值（coal 或 optimal，后端按 mode 计算） */
  main_value?: number | null
}

/** 因素节点（含子系统内权重） */
export interface LossFactor extends LossNode {
  contribution_to_subsystem: number
}

/** 子系统节点（含对总量权重 + 下属因素） */
export interface LossSubsystem extends LossNode {
  contribution_to_total: number
  factors: LossFactor[]
  factor_count: number
}

/** 因素排名项（扁平，含归属子系统） */
export interface LossFactorRankItem extends LossNode {
  subsystem: string
}

/** 耗差分析结果 = 偏差分解树（/analysis/loss、/analysis/historical-loss 的 result） */
export interface LossAnalysisResult {
  mode: 'historical' | 'realtime'
  unit_id: string
  period?: { start: string; end: string }
  aggregation?: string
  total_data_points: number
  analysis_time: string
  elapsed_ms: number
  total: LossNode
  subsystems: LossSubsystem[]
  factor_ranking: LossFactorRankItem[]
  key_findings: string[]
  report: string
  suggestions: string[]
}

// ---- Benchmark Analysis ----

export interface BenchmarkGap {
  indicator: string
  this_unit: number
  peer_avg: number
  gap: number
  unit: string
}

export interface BenchmarkAnalysisResult {
  analysis_time: string
  unit_id: string
  peer_group: string
  period: string
  gaps: BenchmarkGap[]
  strengths: BenchmarkGap[]
  weaknesses: BenchmarkGap[]
}

// ---- Decomposition Analysis ----

export interface DecompositionResult {
  total_loss: number
  total_optimal_loss: number
  total: LossNode
  subsystems: LossSubsystem[]
  factor_ranking: LossFactorRankItem[]
}

// ---- Root Cause Analysis ----

export interface RootCauseResult {
  tool: string
  result: string
  error?: string
}

// ---- Warnings ----

export interface Warning {
  id: string
  level: string
  source: string
  message: string
  parameter: string
  value: number
  threshold: number
  unit: string
  time: string
  status: 'active' | 'resolved'
}

export interface WarningDetail extends Warning {
  suggestions: string[]
  history: WarningHistoryEntry[]
}

export interface WarningHistoryEntry {
  time: string
  value: number
  status: string
}

export interface WarningListResponse {
  warnings: Warning[]
  total: number
}

// ---- Schedule Tasks ----

export interface ScheduleTask {
  job_id: string
  task_type: string
  interval_seconds: number
  next_run?: string
  last_run?: string
}

export interface ExecutionLog {
  timestamp: string
  trigger_type: string
  task_type: string
  status: 'success' | 'error'
  result?: string
}

export interface TriggerRequest {
  task_type: string
}

export interface AddTaskRequest {
  task_type: string
  interval_seconds: number
}

// ---- Chat ----

export interface DebugLogEntry {
  step: string
  status: string
  elapsed_ms?: number
  tool?: string
  detail?: string
  model?: string
  provider?: string
  tools_registered?: string[]
  tool_calls_requested?: string[]
  result_size?: number
  truncated?: boolean
  args?: Record<string, unknown>
  total_ms?: number
  tools_used?: number
  answer_length?: number
  direct_answer?: boolean
  response_preview?: string
}

export interface ChatCitation {
  tool: string
  label: string
  summary: string
}

export interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
  citations?: ChatCitation[]
  debug_logs?: DebugLogEntry[]
  timestamp?: string
}

export interface ChatRequest {
  message: string
  session_id?: string
}

export interface ChatResponse {
  answer: string
  citations: ChatCitation[]
  tool_results: ToolResult[]
  debug_logs: DebugLogEntry[]
}

// ---- Chat Sessions ----

export interface ChatSession {
  id: string
  title: string
  created: string
  updated: string
  message_count: number
}

export interface ChatSessionDetail extends ChatSession {
  messages: ChatMessage[]
}

export interface ToolResult {
  tool: string
  result: string
}

// ---- WebSocket Chat ----

export interface WsChatMessage {
  message: string
}

export interface WsChatResponse {
  type: 'answer' | 'error'
  content: string
  tool_results?: ToolResult[]
}

// ---- Dictionary: Parameters ----

export interface ParameterDefinition {
  id: string
  name: string
  unit: string
  location: string
  normal_range: [number, number]
  source: string
  update_freq: string
}

export interface ParameterListResponse {
  parameters: ParameterDefinition[]
  total: number
}

// ---- Dictionary: Baselines ----

export interface BaselineConfig {
  parameter_id: string
  parameter_name: string
  model_type: string
  features: string[]
  accuracy: number
}

export interface BaselineListResponse {
  baselines: BaselineConfig[]
  total: number
}

// ---- Dictionary: Benchmark Indicators ----

export interface BenchmarkIndicator {
  id: string
  name: string
  unit: string
  source: string
  peer_avg: number
}

export interface BenchmarkIndicatorListResponse {
  indicators: BenchmarkIndicator[]
  total: number
}

// ---- Knowledge: Models ----

export interface ModelEntry {
  id: string
  name: string
  url: string
  method: string
  input_params: string[]
  output_format: string
  status: 'online' | 'offline'
  last_check: string
}

export interface ModelListResponse {
  models: ModelEntry[]
  total: number
}

export interface ModelHealthResponse {
  id: string
  status: string
  last_check: string
}

// ---- Knowledge: Maintenance ----

export interface MaintenanceKnowledge {
  id: string
  title: string
  category: string
  type: string
  equipment?: string
  severity?: string
  keywords: string[]
  symptoms?: string
  analysis?: string
  solution?: string
  prevention?: string
  updated: string
  source?: 'manual' | 'upload' | 'vector'
  content_type?: 'text' | 'document' | 'image'
}

export interface MaintenanceListResponse {
  items: MaintenanceKnowledge[]
  total: number
}

// ---- Knowledge: Vector KB Sources ----

// ---- Knowledge: Wiki 技术知识库 ----

export type WikiEntryType = 'content_summary' | 'entity' | 'concept' | 'comparative' | 'overview'

export interface WikiEntryMeta {
  id: string
  title: string
  type: WikiEntryType
  category: string
  tags: string[]
  equipment?: string
  severity?: string
  source_file?: string
  concept_subcategory?: string
  related_entries?: string[]
  created: string
  updated: string
}

export interface WikiEntry extends WikiEntryMeta {
  content: string
}

export interface WikiEntryListResponse {
  entries: WikiEntryMeta[]
  total: number
  page: number
  page_size: number
}

export interface WikiStatsResponse {
  total_entries: number
  by_type: Record<string, number>
  by_category: Record<string, number>
  recent_updates: WikiEntryMeta[]
}

export interface WikiUploadResult {
  success: boolean
  source_file: string
  entries_created: number
  entry_ids: string[]
  processing_time_ms: number
  message: string
}

export interface WikiQAResponse {
  answer: string
  citations: WikiCitation[]
  processing_time_ms?: number
}

export interface WikiCitation {
  entry_id: string
  title: string
  type: WikiEntryType
  category: string
  relevance_score?: number
  snippet: string
}

export interface RawFileInfo {
  name: string
  size: number
  modified: string
  type: string
}

export interface WikiGraphNode {
  id: string
  name: string
  type: WikiEntryType
  category: string
  color: string
  label: string
  degree: number
}

export interface WikiGraphEdge {
  source: string
  target: string
  weight: number
}

export interface WikiGraphData {
  nodes: WikiGraphNode[]
  edges: WikiGraphEdge[]
}

// ---- Knowledge: Vector KB Sources ----

export interface VectorKBSource {
  id: string
  name: string
  retrieve_url: string
  ocr_url?: string
  minio_url?: string
  minio_bucket?: string
  doc_count: number
  status: 'connected' | 'disconnected'
  default_final_top_k?: number
  default_hyde_mode?: boolean
  default_query_decomposition_mode?: boolean
}

export interface VectorKBSourceListResponse {
  sources: VectorKBSource[]
  total: number
}

export interface VectorRetrieveChunk {
  original_id: number
  document_id: string | null
  text: string
  source: string
  title: string
  score: number
  knowledge_tags: string
}

export interface VectorRetrieveResponse {
  results: VectorRetrieveChunk[]
  total: number
  latency_ms?: number
}

export interface VectorQAResponse {
  answer: string
  chunks: VectorRetrieveChunk[]
  processing_time_ms?: number
}

// ---- Model connectivity test ----

export interface ModelTestResult {
  success: boolean
  status_code?: number
  latency_ms?: number
  last_check?: string
  message?: string
  error?: string
}

// ---- Knowledge: Expert Rules ----

export interface ExpertRule {
  id: string
  name: string
  condition: string
  conclusion: string
  confidence: number
  severity?: string
  related_params?: string[]
  recommended_actions?: string
  symptom_tag?: string
  subsystem_tag?: string
  root_cause_tag?: string
  trigger_rule_id?: string
}

export interface ExpertRuleListResponse {
  rules: ExpertRule[]
  total: number
}

// ---- Knowledge: Causal Graph ----

export interface CausalNode {
  id: string
  name: string
  type: 'symptom' | 'subsystem' | 'root_cause' | 'trigger_rule'
}

export interface CausalEdge {
  source: string
  target: string
  weight: number
}

export interface CausalGraph {
  nodes: CausalNode[]
  edges: CausalEdge[]
}

// ---- Workflow ----

export interface WorkflowNode {
  id: string
  type: string
  label: string
  position: { x: number; y: number }
  config: Record<string, unknown>
}

export interface WorkflowEdge {
  id: string
  source: string
  target: string
  sourceHandle?: string
}

export interface WorkflowDefinition {
  id: string
  name: string
  description: string
  nodes: WorkflowNode[]
  edges: WorkflowEdge[]
  updated_at?: string
}

export interface NodeConfigField {
  key: string
  label: string
  type: 'text' | 'textarea' | 'select' | 'multiselect' | 'number'
  default?: unknown
  options?: string[]
}

export interface NodeTypeDef {
  type: string
  label: string
  category: string
  icon: string
  color: string
  description: string
  config_fields: NodeConfigField[]
}

export interface ExecutionLogEntry {
  node: string
  type: string
  label: string
  status: 'ok' | 'error' | 'skipped'
  elapsed_ms: number
  detail?: string
}

export interface ExecutionResult {
  status: string
  total_ms: number
  logs: ExecutionLogEntry[]
  final_output: unknown
  state_keys: string[]
}

// ---- Root Cause Analysis ----

export interface AnomalyItem {
  param: string
  value: number
  threshold: number
  direction: string
}

export interface TriggeredRule {
  rule_id: string
  rule_name: string
  confidence: number
  conclusion: string
  severity: string
  symptom_tag: string
  subsystem_tag: string
  root_cause_tag: string
  trigger_rule_id: string
  matched_params: Record<string, { value: number; threshold: number; op: string }>
  recommended_actions: string
}

export interface DiagnosisChain {
  chain: string[]
  confidence: number
  severity: string
  rule_id: string
  rule_name: string
  conclusion: string
  recommended_actions: string
}

export interface WikiRef {
  id: string
  title: string
  snippet: string
  relevance_score?: number
}

export interface RootCauseAnalysisResult {
  status: 'triggered' | 'no_rule_matched'
  anomalies: AnomalyItem[]
  triggered_rules: TriggeredRule[]
  diagnosis_chains: DiagnosisChain[]
  wiki_references: WikiRef[]
  suggestions: string[]
  elapsed_ms: number
}

// ---- Generic API Response ----

export interface ApiErrorResponse {
  error: string
}

export interface ApiSuccessResponse {
  success: boolean
  message?: string
}

// ---- Skills ----

export interface SkillInputField {
  name: string
  type: 'string' | 'number' | 'boolean' | 'object' | 'array'
  description: string
  required: boolean
  default?: unknown
}

export interface SkillOutputField {
  name: string
  type: 'string' | 'number' | 'boolean' | 'object' | 'array'
  description: string
}

export interface SkillDefinition {
  name: string
  version: string
  description: string
  skill_type: 'http' | 'dataset' | 'workflow' | 'python' | 'shell' | 'db'
  trigger_words: string[]
  inputs: SkillInputField[]
  outputs: SkillOutputField[]
  execution: Record<string, unknown>
  enabled: boolean
  timeout: number
  sandbox: boolean
}

export interface SkillCreateRequest {
  name: string
  description: string
  skill_type: 'http' | 'dataset' | 'workflow' | 'python' | 'shell' | 'db'
  version?: string
  trigger_words?: string[]
  inputs?: SkillInputField[]
  outputs?: SkillOutputField[]
  execution: Record<string, unknown>
  enabled?: boolean
}

export interface SkillTypeOption {
  value: string
  label: string
  description: string
  execution_schema: Record<string, string>
}

export interface SkillExecuteResult {
  status: 'success' | 'error'
  data?: unknown
  error?: string
  elapsed_ms?: number
  skill?: string
}

export interface SkillFileInfo {
  path: string
  name: string
  size: number
}

export interface SkillFileContent {
  path: string
  content: string | null
  binary: boolean
  size: number
}

// ---- Data Import ----

export interface ImportPreview {
  job_id: number
  filename: string
  file_type: string
  columns: string[]
  preview_rows: Record<string, string>[]
  row_count: number
  detected_timestamp_column: string | null
  format_hint: 'wide' | 'long'
}

export interface ImportColumnMapping {
  timestamp_column: string
  timestamp_format?: string
  format_type: 'wide' | 'long'
  unit_id: string
  column_map?: Record<string, string>
  long_param_column?: string
  long_value_column?: string
}

export interface ImportJob {
  id: number
  filename: string
  file_type: string
  file_size: number
  status: 'pending' | 'preview' | 'parsing' | 'validating' | 'storing' | 'completed' | 'error'
  total_rows: number
  imported_rows: number
  skipped_rows: number
  error_message: string | null
  format_type: string
  unit_id: string
  created_at: string | null
  completed_at: string | null
}

// ---- Historical Data Query ----

export interface TimeRangeInfo {
  has_data: boolean
  unit_id: string
  min_timestamp?: string
  max_timestamp?: string
  total_points?: number
}

export interface TimeSeriesQueryResponse {
  data: Record<string, (number | null | string)[]>
  period_days: number
  point_count: number
}

export interface ParameterStat {
  has_data: boolean
  parameter_key: string
  parameter_name?: string
  unit?: string
  count: number
  mean: number | null
  std: number | null
  min: number | null
  max: number | null
  normal_min: number | null
  normal_max: number | null
  out_of_range_count: number
}

export interface ParameterTrendResponse {
  parameter_key: string
  data: Record<string, (number | null | string)[]>
  stats: ParameterStat
  period_days: number
}

// ---- Auth ----

export interface LoginRequest {
  username: string
  password: string
}

export interface LoginResponse {
  access_token: string
  token_type: string
  user: UserInfo
}

export interface UserInfo {
  id: number
  username: string
  display_name: string
  email: string
  phone: string
  role: 'admin' | 'engineer' | 'viewer'
  org_id: number | null
  org_name?: string
  is_active: boolean
  last_login: string | null
  created_at: string | null
}

export interface UserListResponse {
  users: UserInfo[]
  total: number
  page: number
  page_size: number
}

export interface UserCreateRequest {
  username: string
  password: string
  display_name?: string
  email?: string
  phone?: string
  role?: string
  org_id?: number | null
}

export interface Organization {
  id: number
  name: string
  parent_id: number | null
  code: string
  description: string
  sort_order: number
  is_active: boolean
  created_at: string | null
  children?: Organization[]
}

export interface OrganizationTreeResponse {
  organizations: Organization[]
}

export interface ChangePasswordRequest {
  old_password: string
  new_password: string
}
