<template>
  <div class="interface-management-page">
    <h2 style="margin: 0 0 6px; font-size: 20px;">统一接口资源管理</h2>
    <p class="page-desc">
      统一登记与调试第三方系统接口（消缺系统、运维管理系统、点巡检系统等）。
      调试请求由后端代理转发，每次调用自动记录日志。
    </p>

    <el-tabs v-model="activeTab" style="margin-top: 8px;">
      <!-- ── Tab 1: 接口资源 ── -->
      <el-tab-pane label="接口资源" name="apis">
        <div class="toolbar">
          <el-input
            v-model="search"
            placeholder="搜索接口名称 / URL / 目标系统"
            clearable
            style="width: 260px;"
            :prefix-icon="Search"
          />
          <span class="toolbar-count">共 {{ filteredApis.length }} 个接口</span>
          <el-button type="primary" :icon="Plus" style="margin-left: auto;" @click="openCreate">新建接口</el-button>
        </div>

        <el-table :data="filteredApis" v-loading="loadingApis" stripe>
          <el-table-column label="接口名称" min-width="170">
            <template #default="{ row }">
              <div class="api-name">{{ row.name }}</div>
              <div v-if="row.description" class="api-desc">{{ row.description }}</div>
            </template>
          </el-table-column>
          <el-table-column label="目标系统" width="120">
            <template #default="{ row }">
              <el-tag size="small" :type="systemTagType(row.system)" effect="plain">{{ row.system }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="方法" width="80">
            <template #default="{ row }">
              <el-tag size="small" :type="methodTagType(row.method)">{{ row.method }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="url" label="URL" min-width="220" show-overflow-tooltip />
          <el-table-column label="认证" width="90">
            <template #default="{ row }">{{ authLabel(row.auth_type) }}</template>
          </el-table-column>
          <el-table-column label="状态" width="80">
            <template #default="{ row }">
              <el-tag size="small" :type="row.enabled ? 'success' : 'info'">{{ row.enabled ? '启用' : '停用' }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="updated_at" label="更新时间" width="160" />
          <el-table-column label="操作" width="200" fixed="right">
            <template #default="{ row }">
              <el-button size="small" type="primary" link @click="openDebug(row)">调试</el-button>
              <el-button size="small" link @click="openEdit(row)">编辑</el-button>
              <el-popconfirm title="确定删除此接口？" @confirm="handleDelete(row.id)" confirm-button-text="删除" cancel-button-text="取消">
                <template #reference>
                  <el-button size="small" type="danger" link>删除</el-button>
                </template>
              </el-popconfirm>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>

      <!-- ── Tab 2: 调试日志 ── -->
      <el-tab-pane :label="`调试日志${logsTotal ? ` (${logsTotal})` : ''}`" name="logs">
        <div class="toolbar">
          <el-select v-model="logFilterApiId" placeholder="全部接口" clearable style="width: 220px;" @change="loadLogs">
            <el-option v-for="a in apis" :key="a.id" :value="a.id" :label="a.name" />
          </el-select>
          <el-button :icon="Refresh" @click="loadLogs">刷新</el-button>
          <el-popconfirm title="确定清空当前筛选范围的全部日志？" @confirm="handleClearLogs" confirm-button-text="清空" cancel-button-text="取消">
            <template #reference>
              <el-button type="danger" plain :icon="Delete">清空日志</el-button>
            </template>
          </el-popconfirm>
        </div>

        <el-table :data="logs" v-loading="loadingLogs" stripe>
          <el-table-column prop="created_at" label="时间" width="160" />
          <el-table-column label="接口" min-width="150">
            <template #default="{ row }">
              <div class="api-name">{{ row.api_name }}</div>
            </template>
          </el-table-column>
          <el-table-column label="请求" min-width="200" show-overflow-tooltip>
            <template #default="{ row }">{{ row.method }} {{ row.url }}</template>
          </el-table-column>
          <el-table-column label="状态码" width="90">
            <template #default="{ row }">
              <el-tag v-if="row.status_code !== null" size="small" :type="row.ok ? 'success' : 'danger'">{{ row.status_code }}</el-tag>
              <el-tag v-else size="small" type="warning">失败</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="耗时" width="90">
            <template #default="{ row }">{{ row.elapsed_ms }} ms</template>
          </el-table-column>
          <el-table-column label="结果摘要" min-width="220" show-overflow-tooltip>
            <template #default="{ row }">{{ row.error || row.response_excerpt || '-' }}</template>
          </el-table-column>
          <el-table-column label="操作" width="80" fixed="right">
            <template #default="{ row }">
              <el-button size="small" link type="primary" @click="logDetail = row">详情</el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>
    </el-tabs>

    <!-- ── 新建 / 编辑接口 ── -->
    <el-dialog v-model="formVisible" :title="editingId ? '编辑接口' : '新建接口'" width="640px" destroy-on-close>
      <el-form :model="form" label-width="92px" label-position="right">
        <el-form-item label="接口名称" required>
          <el-input v-model="form.name" placeholder="例：消缺工单创建" maxlength="50" />
        </el-form-item>
        <el-form-item label="目标系统">
          <el-select v-model="form.system" filterable allow-create default-first-option style="width: 100%;" placeholder="选择或输入系统名称">
            <el-option v-for="s in systemOptions" :key="s" :value="s" :label="s" />
          </el-select>
        </el-form-item>
        <el-form-item label="请求方法">
          <el-select v-model="form.method" style="width: 140px;">
            <el-option v-for="m in methodOptions" :key="m" :value="m" :label="m" />
          </el-select>
          <el-input-number v-model="form.timeout" :min="1" :max="120" style="margin-left: 12px; width: 130px;" />
          <span class="field-hint-inline">超时（秒）</span>
        </el-form-item>
        <el-form-item label="URL" required>
          <el-input v-model="form.url" placeholder="http://third-party-system/api/..." />
        </el-form-item>
        <el-form-item label="认证方式">
          <el-select v-model="form.auth_type" style="width: 160px;">
            <el-option label="无认证" value="none" />
            <el-option label="Bearer Token" value="bearer" />
            <el-option label="Basic（账号:密码）" value="basic" />
            <el-option label="API Key（请求头）" value="apikey" />
          </el-select>
        </el-form-item>
        <template v-if="form.auth_type !== 'none'">
          <el-form-item v-if="form.auth_type === 'apikey'" label="Header 名">
            <el-input v-model="form.header_key" placeholder="例：X-API-Key" style="width: 220px;" />
          </el-form-item>
          <el-form-item :label="form.auth_type === 'basic' ? '账号密码' : 'Token'">
            <el-input
              v-model="form.auth_token"
              :placeholder="form.auth_type === 'basic' ? '格式：用户名:密码（自动 Base64 编码）' : '认证 Token / API Key'"
              show-password
            />
            <div v-if="editingId && form.auth_token.includes('****')" class="field-hint">已保存密钥（掩码显示），保持不变则沿用原值</div>
          </el-form-item>
        </template>
        <el-form-item label="请求头">
          <el-input v-model="form.headers" type="textarea" :rows="3" placeholder='可选，JSON 对象，例：{"Content-Type": "application/json"}' />
        </el-form-item>
        <el-form-item label="请求体">
          <el-input v-model="form.body" type="textarea" :rows="4" placeholder="可选，GET 请求自动忽略；支持 JSON / XML / 表单文本" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="form.description" type="textarea" :rows="2" maxlength="200" placeholder="接口用途、调用时机等说明" />
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="form.enabled" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="formVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="handleSave">保存</el-button>
      </template>
    </el-dialog>

    <!-- ── 在线调试 ── -->
    <el-drawer v-model="debugVisible" :title="`接口调试${debugTarget ? '：' + debugTarget.name : ''}`" size="620px" destroy-on-close>
      <template v-if="debugTarget">
        <div class="debug-meta">
          <el-tag size="small" :type="methodTagType(debugTarget.method)">{{ debugTarget.method }}</el-tag>
          <span class="debug-url">{{ debugTarget.url }}</span>
        </div>

        <div class="debug-section-title">请求头（覆盖默认值）</div>
        <el-input v-model="debugHeaders" type="textarea" :rows="3" spellcheck="false" />

        <div class="debug-section-title">请求体</div>
        <el-input v-model="debugBody" type="textarea" :rows="5" spellcheck="false" placeholder="请求体内容" />

        <el-button type="primary" :loading="debugging" style="width: 100%; margin-top: 12px;" @click="handleSendDebug">
          发送请求
        </el-button>

        <template v-if="debugResult">
          <div class="debug-result-bar">
            <el-tag v-if="debugResult.success" type="success">HTTP {{ debugResult.status_code }} · {{ debugResult.elapsed_ms }} ms</el-tag>
            <el-tag v-else type="danger">请求失败 · {{ debugResult.elapsed_ms ?? '-' }} ms</el-tag>
            <span v-if="debugResult.content_type" class="field-hint-inline">{{ debugResult.content_type }}</span>
          </div>
          <el-alert v-if="debugResult.error" :title="debugResult.error" type="error" :closable="false" style="margin-bottom: 10px;" />

          <div class="debug-section-title">响应头</div>
          <pre class="debug-pre">{{ formatHeaders(debugResult.response_headers) }}</pre>

          <div class="debug-section-title">响应体</div>
          <pre class="debug-pre">{{ prettyBody(debugResult.response_body) }}</pre>
        </template>
      </template>
    </el-drawer>

    <!-- ── 日志详情 ── -->
    <el-dialog v-model="logDetailVisible" title="调用日志详情" width="680px">
      <template v-if="logDetail">
        <el-descriptions :column="2" border size="small" style="margin-bottom: 12px;">
          <el-descriptions-item label="时间">{{ logDetail.created_at }}</el-descriptions-item>
          <el-descriptions-item label="接口">{{ logDetail.api_name }}</el-descriptions-item>
          <el-descriptions-item label="状态码">
            <el-tag v-if="logDetail.status_code !== null" size="small" :type="logDetail.ok ? 'success' : 'danger'">{{ logDetail.status_code }}</el-tag>
            <el-tag v-else size="small" type="warning">失败</el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="耗时">{{ logDetail.elapsed_ms }} ms</el-descriptions-item>
          <el-descriptions-item label="请求" :span="2">{{ logDetail.method }} {{ logDetail.url }}</el-descriptions-item>
        </el-descriptions>
        <div class="debug-section-title">请求头（敏感信息已脱敏）</div>
        <pre class="debug-pre">{{ prettyHeaders(logDetail.request_headers) }}</pre>
        <div class="debug-section-title">请求体</div>
        <pre class="debug-pre">{{ logDetail.request_body || '（空）' }}</pre>
        <div class="debug-section-title">{{ logDetail.error ? '错误信息' : '响应摘要' }}</div>
        <pre class="debug-pre">{{ logDetail.error || logDetail.response_excerpt || '（空）' }}</pre>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { Delete, Plus, Refresh, Search } from '@element-plus/icons-vue'
import {
  clearIntegrationLogs,
  createIntegrationApi,
  deleteIntegrationApi,
  getIntegrationApis,
  getIntegrationLogs,
  testIntegrationApi,
  updateIntegrationApi,
  type IntegrationApi,
  type IntegrationDebugResult,
  type IntegrationLogEntry,
  type IntegrationApiPayload,
} from '../api'

// ---- 列表状态 ----
const activeTab = ref<'apis' | 'logs'>('apis')
const apis = ref<IntegrationApi[]>([])
const loadingApis = ref(false)
const search = ref('')

const logs = ref<IntegrationLogEntry[]>([])
const logsTotal = ref(0)
const loadingLogs = ref(false)
const logFilterApiId = ref('')

const systemOptions = ['消缺系统', '运维管理系统', '点巡检系统', '其他']
const methodOptions = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE']

const filteredApis = computed(() => {
  const q = search.value.trim().toLowerCase()
  if (!q) return apis.value
  return apis.value.filter(a =>
    a.name.toLowerCase().includes(q) ||
    a.url.toLowerCase().includes(q) ||
    a.system.toLowerCase().includes(q),
  )
})

// ---- 表格标签样式 ----
function systemTagType(system: string): '' | 'success' | 'warning' | 'danger' | 'info' {
  const map: Record<string, '' | 'success' | 'warning' | 'danger' | 'info'> = {
    消缺系统: 'warning',
    运维管理系统: 'success',
    点巡检系统: 'danger',
  }
  return map[system] ?? 'info'
}

function methodTagType(method: string): '' | 'success' | 'warning' | 'danger' | 'info' {
  const map: Record<string, '' | 'success' | 'warning' | 'danger' | 'info'> = {
    GET: 'success', POST: '', PUT: 'warning', PATCH: 'info', DELETE: 'danger',
  }
  return map[method] ?? 'info'
}

function authLabel(authType: string): string {
  const map: Record<string, string> = { none: '无', bearer: 'Bearer', basic: 'Basic', apikey: 'API Key' }
  return map[authType] ?? authType
}

// ---- 加载 ----
async function loadApis() {
  loadingApis.value = true
  try {
    const res = await getIntegrationApis()
    apis.value = res.apis
  } catch (e: unknown) {
    ElMessage.error('加载接口列表失败：' + (e instanceof Error ? e.message : String(e)))
  } finally {
    loadingApis.value = false
  }
}

async function loadLogs() {
  loadingLogs.value = true
  try {
    const res = await getIntegrationLogs({
      api_id: logFilterApiId.value || undefined,
      limit: 200,
    })
    logs.value = res.logs
    logsTotal.value = res.total
  } catch (e: unknown) {
    ElMessage.error('加载日志失败：' + (e instanceof Error ? e.message : String(e)))
  } finally {
    loadingLogs.value = false
  }
}

onMounted(loadApis)
watch(activeTab, (tab) => {
  if (tab === 'logs') loadLogs()
})

// ---- 新建 / 编辑 ----
const formVisible = ref(false)
const saving = ref(false)
const editingId = ref('')

const emptyForm = (): IntegrationApiPayload => ({
  name: '',
  system: '其他',
  method: 'GET',
  url: '',
  auth_type: 'none',
  auth_token: '',
  header_key: '',
  headers: '',
  body: '',
  timeout: 15,
  description: '',
  enabled: true,
})

const form = ref<IntegrationApiPayload>(emptyForm())

function openCreate() {
  editingId.value = ''
  form.value = emptyForm()
  formVisible.value = true
}

function openEdit(row: IntegrationApi) {
  editingId.value = row.id
  form.value = {
    name: row.name,
    system: row.system,
    method: row.method,
    url: row.url,
    auth_type: row.auth_type,
    auth_token: row.auth_token, // 掩码值原样回传，后端识别后保留原值
    header_key: row.header_key,
    headers: row.headers,
    body: row.body,
    timeout: row.timeout,
    description: row.description,
    enabled: row.enabled,
  }
  formVisible.value = true
}

async function handleSave() {
  if (!form.value.name.trim() || !form.value.url.trim()) {
    ElMessage.warning('请填写接口名称与 URL')
    return
  }
  saving.value = true
  try {
    if (editingId.value) {
      await updateIntegrationApi(editingId.value, form.value)
      ElMessage.success('接口已更新')
    } else {
      await createIntegrationApi(form.value)
      ElMessage.success('接口已创建')
    }
    formVisible.value = false
    await loadApis()
  } catch (e: unknown) {
    const detail = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    ElMessage.error(detail || '保存失败：' + (e instanceof Error ? e.message : String(e)))
  } finally {
    saving.value = false
  }
}

async function handleDelete(id: string) {
  try {
    await deleteIntegrationApi(id)
    ElMessage.success('接口已删除')
    await loadApis()
  } catch (e: unknown) {
    ElMessage.error('删除失败：' + (e instanceof Error ? e.message : String(e)))
  }
}

// ---- 在线调试 ----
const debugVisible = ref(false)
const debugTarget = ref<IntegrationApi | null>(null)
const debugHeaders = ref('')
const debugBody = ref('')
const debugging = ref(false)
const debugResult = ref<IntegrationDebugResult | null>(null)

function openDebug(row: IntegrationApi) {
  debugTarget.value = row
  debugHeaders.value = row.headers || ''
  debugBody.value = row.body || ''
  debugResult.value = null
  debugVisible.value = true
}

async function handleSendDebug() {
  if (!debugTarget.value || debugging.value) return
  debugging.value = true
  debugResult.value = null
  try {
    debugResult.value = await testIntegrationApi(debugTarget.value.id, {
      headers: debugHeaders.value,
      body: debugBody.value,
    })
    if (activeTab.value === 'logs') await loadLogs()
  } catch (e: unknown) {
    const detail = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    ElMessage.error(detail || '调试请求失败：' + (e instanceof Error ? e.message : String(e)))
  } finally {
    debugging.value = false
  }
}

// ---- 日志 ----
const logDetail = ref<IntegrationLogEntry | null>(null)
const logDetailVisible = ref(false)
watch(logDetail, (v) => { logDetailVisible.value = !!v })
watch(logDetailVisible, (v) => { if (!v) logDetail.value = null })

async function handleClearLogs() {
  try {
    const res = await clearIntegrationLogs(logFilterApiId.value || undefined)
    ElMessage.success(`已清空 ${res.removed} 条日志`)
    await loadLogs()
  } catch (e: unknown) {
    ElMessage.error('清空失败：' + (e instanceof Error ? e.message : String(e)))
  }
}

// ---- 格式化 ----
function formatHeaders(headers?: Record<string, string>): string {
  if (!headers) return '（无）'
  return Object.entries(headers).map(([k, v]) => `${k}: ${v}`).join('\n') || '（无）'
}

function prettyHeaders(raw: string): string {
  if (!raw) return '（空）'
  try {
    return JSON.stringify(JSON.parse(raw), null, 2)
  } catch {
    return raw
  }
}

function prettyBody(raw?: string): string {
  if (!raw) return '（空响应体）'
  try {
    return JSON.stringify(JSON.parse(raw), null, 2)
  } catch {
    return raw
  }
}
</script>

<style scoped>
.interface-management-page {
  padding: 4px 2px;
}

.page-desc {
  margin: 0;
  color: #909399;
  font-size: 13px;
}

.toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
}

.toolbar-count {
  color: #909399;
  font-size: 13px;
}

.api-name {
  font-weight: 500;
}

.api-desc {
  font-size: 12px;
  color: #909399;
  margin-top: 2px;
}

.field-hint {
  font-size: 12px;
  color: #909399;
  line-height: 1.5;
  margin-top: 4px;
}

.field-hint-inline {
  font-size: 12px;
  color: #909399;
  margin-left: 8px;
}

.debug-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
}

.debug-url {
  font-size: 13px;
  color: #606266;
  word-break: break-all;
}

.debug-section-title {
  font-size: 13px;
  font-weight: 600;
  color: #303133;
  margin: 14px 0 6px;
}

.debug-result-bar {
  display: flex;
  align-items: center;
  margin-top: 14px;
}

.debug-pre {
  background: #f5f7fa;
  border: 1px solid #ebeef5;
  border-radius: 4px;
  padding: 10px;
  font-size: 12px;
  font-family: Consolas, Monaco, monospace;
  white-space: pre-wrap;
  word-break: break-all;
  max-height: 320px;
  overflow: auto;
  margin: 0;
}
</style>
