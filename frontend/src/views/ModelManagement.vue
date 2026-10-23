<script setup lang="ts">
// 模型管理 — PRD v2.0 八.1（仅超管）
// Tab1 LLM 大模型：litellm 式多模型接入（CRUD / 联通测试 / 默认与场景路由 / Key 掩码）
// Tab2 小模型接口：已部署小模型 API 注册与联通测试（自原「模型与知识库」页迁入）
// Tab3 算法模型：机器学习/时序算法统一纳管（XGB 异动检测、基准值回归等）
import { ref, reactive, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import * as api from '../api'
import type {
  LlmModelEntry, LlmModelListResponse, LlmModelPayload,
  MlModelEntry, MlModelListResponse, MlModelPayload,
} from '../api'
import type { ModelEntry, ModelTestResult } from '../types'

const activeTab = ref('llm')

// ─────────────────────────────────────────────
// Tab 1: LLM 大模型
// ─────────────────────────────────────────────

const llmList = ref<LlmModelListResponse | null>(null)
const llmLoading = ref(false)
const llmTesting = ref<Record<string, boolean>>({})
const llmTestResults = ref<Record<string, { success: boolean; latency_ms?: number; error?: string }>>({})
const showLlmDialog = ref(false)
const editingLlmId = ref<string | null>(null)
const showRoutingDialog = ref(false)

const llmForm = reactive<LlmModelPayload>({
  name: '', base_url: '', api_key: '', model_name: '',
  temperature: 0.3, max_tokens: 4000, timeout: 120,
  thinking_disabled: true, enabled: true, remark: '',
})

const routingForm = reactive<{
  default_model_id: string | null
  scenario_routes: Record<string, string>
}>({ default_model_id: null, scenario_routes: {} })

async function loadLlmModels() {
  llmLoading.value = true
  try {
    llmList.value = await api.getLlmModels()
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '加载失败')
  } finally {
    llmLoading.value = false
  }
}

function openLlmCreate() {
  editingLlmId.value = null
  Object.assign(llmForm, {
    name: '', base_url: '', api_key: '', model_name: '',
    temperature: 0.3, max_tokens: 4000, timeout: 120,
    thinking_disabled: true, enabled: true, remark: '',
  })
  showLlmDialog.value = true
}

function openLlmEdit(row: LlmModelEntry) {
  editingLlmId.value = row.id
  Object.assign(llmForm, {
    name: row.name, base_url: row.base_url, api_key: row.api_key, model_name: row.model_name,
    temperature: row.temperature, max_tokens: row.max_tokens, timeout: row.timeout,
    thinking_disabled: row.thinking_disabled, enabled: row.enabled, remark: row.remark,
  })
  showLlmDialog.value = true
}

async function saveLlmModel() {
  if (!llmForm.name || !llmForm.base_url || !llmForm.model_name) {
    ElMessage.warning('请填写名称、端点地址和模型 ID')
    return
  }
  try {
    if (editingLlmId.value) {
      await api.updateLlmModel(editingLlmId.value, { ...llmForm })
      ElMessage.success('模型已更新')
    } else {
      await api.createLlmModel({ ...llmForm })
      ElMessage.success('模型已添加')
    }
    showLlmDialog.value = false
    await loadLlmModels()
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '保存失败')
  }
}

async function removeLlmModel(row: LlmModelEntry) {
  await ElMessageBox.confirm(`确认删除模型「${row.name}」？`, '删除确认', { type: 'warning' })
  try {
    await api.deleteLlmModel(row.id)
    ElMessage.success('已删除')
    await loadLlmModels()
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '删除失败')
  }
}

async function handleTestLlm(row: LlmModelEntry) {
  llmTesting.value[row.id] = true
  try {
    const result = await api.testLlmModel(row.id)
    llmTestResults.value[row.id] = result
    if (result.success) ElMessage.success(`${row.name}: 联通成功 (${result.latency_ms}ms)`)
    else ElMessage.warning(`${row.name}: ${result.error || '联通失败'}`)
    await loadLlmModels()
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '测试请求失败')
  } finally {
    llmTesting.value[row.id] = false
  }
}

function openRouting() {
  routingForm.default_model_id = llmList.value?.default_model_id ?? null
  routingForm.scenario_routes = { ...(llmList.value?.scenario_routes ?? {}) }
  showRoutingDialog.value = true
}

async function saveRouting() {
  try {
    await api.setLlmRouting({
      default_model_id: routingForm.default_model_id,
      scenario_routes: routingForm.scenario_routes,
    })
    ElMessage.success('路由配置已保存')
    showRoutingDialog.value = false
    await loadLlmModels()
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '保存失败')
  }
}

function scenarioLabel(key: string) {
  return llmList.value?.scenarios.find((s: { key: string; label: string }) => s.key === key)?.label ?? key
}

function isDefault(row: LlmModelEntry) {
  return llmList.value?.default_model_id === row.id
}

function routedScenarios(row: LlmModelEntry): string[] {
  const routes = llmList.value?.scenario_routes ?? {}
  return Object.keys(routes).filter(s => routes[s] === row.id)
}

// ─────────────────────────────────────────────
// Tab 2: 小模型接口（自 ModelKnowledge 迁入）
// ─────────────────────────────────────────────

const smModels = ref<ModelEntry[]>([])
const smTotal = ref(0)
const smLoading = ref(false)
const smTesting = ref<Record<string, boolean>>({})
const smTestResults = ref<Record<string, ModelTestResult>>({})
const showSmDialog = ref(false)
const smForm = reactive({ name: '', url: '', method: 'POST', input_params_text: '', output_format: '' })

async function loadSmModels() {
  smLoading.value = true
  try {
    const r = await api.getModels()
    smModels.value = r.models
    smTotal.value = r.total
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '加载失败')
  } finally {
    smLoading.value = false
  }
}

async function handleTestSm(model: ModelEntry) {
  smTesting.value[model.id] = true
  try {
    const result = await api.testModelConnection(model.id)
    smTestResults.value[model.id] = result
    model.status = result.success ? 'online' : 'offline'
    if (result.last_check) model.last_check = result.last_check
    if (result.success) ElMessage.success(`${model.name}: 联通成功 (${result.latency_ms}ms)`)
    else ElMessage.warning(`${model.name}: ${result.error || result.message || '联通失败'}`)
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '测试请求失败')
  } finally {
    smTesting.value[model.id] = false
  }
}

function handleAddSm() {
  const newModel: ModelEntry = {
    id: `M${String(smModels.value.length + 1).padStart(3, '0')}`,
    name: smForm.name, url: smForm.url, method: smForm.method,
    input_params: smForm.input_params_text.split(',').map(s => s.trim()).filter(Boolean),
    output_format: smForm.output_format, status: 'offline', last_check: '-',
  }
  smModels.value.push(newModel)
  smTotal.value = smModels.value.length
  showSmDialog.value = false
  Object.assign(smForm, { name: '', url: '', method: 'POST', input_params_text: '', output_format: '' })
  ElMessage.success('模型接口已添加，可点击"联通测试"验证')
}

function smStatusType(status: string) {
  return status === 'online' ? 'success' : 'info'
}

// ─────────────────────────────────────────────
// Tab 3: 算法模型纳管
// ─────────────────────────────────────────────

const mlList = ref<MlModelListResponse | null>(null)
const mlLoading = ref(false)
const showMlDialog = ref(false)
const editingMlId = ref<string | null>(null)
const mlForm = reactive<MlModelPayload>({
  name: '', model_type: 'xgb', target: '', version: 'v1',
  status: 'enabled', file_path: '', description: '',
})

async function loadMlModels() {
  mlLoading.value = true
  try {
    mlList.value = await api.getMlModels()
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '加载失败')
  } finally {
    mlLoading.value = false
  }
}

function mlTypeLabel(key: string) {
  return mlList.value?.type_options.find((t: { key: string; label: string }) => t.key === key)?.label ?? key
}

function openMlCreate() {
  editingMlId.value = null
  Object.assign(mlForm, {
    name: '', model_type: 'xgb', target: '', version: 'v1',
    status: 'enabled', file_path: '', description: '',
  })
  showMlDialog.value = true
}

function openMlEdit(row: MlModelEntry) {
  editingMlId.value = row.id
  Object.assign(mlForm, {
    name: row.name, model_type: row.model_type, target: row.target, version: row.version,
    status: row.status, file_path: row.file_path, description: row.description,
  })
  showMlDialog.value = true
}

async function saveMlModel() {
  if (!mlForm.name) {
    ElMessage.warning('请填写模型名称')
    return
  }
  try {
    if (editingMlId.value) {
      await api.updateMlModel(editingMlId.value, { ...mlForm })
      ElMessage.success('算法模型已更新')
    } else {
      await api.createMlModel({ ...mlForm })
      ElMessage.success('算法模型已登记')
    }
    showMlDialog.value = false
    await loadMlModels()
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '保存失败')
  }
}

async function removeMlModel(row: MlModelEntry) {
  await ElMessageBox.confirm(`确认删除算法模型「${row.name}」？`, '删除确认', { type: 'warning' })
  try {
    await api.deleteMlModel(row.id)
    ElMessage.success('已删除')
    await loadMlModels()
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '删除失败')
  }
}

async function toggleMlStatus(row: MlModelEntry) {
  const next = row.status === 'enabled' ? 'disabled' : 'enabled'
  try {
    await api.updateMlModel(row.id, {
      name: row.name, model_type: row.model_type, target: row.target, version: row.version,
      status: next, file_path: row.file_path, description: row.description,
    })
    await loadMlModels()
    ElMessage.success(next === 'enabled' ? '已启用' : '已停用')
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '操作失败')
  }
}

function handleTabChange(tab: string | number) {
  const t = String(tab)
  if (t === 'llm' && !llmList.value) loadLlmModels()
  else if (t === 'small' && smModels.value.length === 0) loadSmModels()
  else if (t === 'ml' && !mlList.value) loadMlModels()
}

onMounted(() => {
  loadLlmModels()
})
</script>

<template>
  <div class="page-model-management">
    <el-card shadow="never" class="mm-card">
      <el-tabs v-model="activeTab" @tab-change="handleTabChange">

        <!-- Tab 1: LLM 大模型 -->
        <el-tab-pane label="LLM 大模型" name="llm">
          <div class="tab-header">
            <span class="total-label">
              共 {{ llmList?.total ?? 0 }} 个模型
              <el-tooltip v-if="llmList" placement="top"
                :content="`未命中路由时回退 .env 配置：${llmList.fallback.base_url} (${llmList.fallback.model_name})`">
                <el-tag size="small" type="info" style="margin-left:6px;">
                  回退: {{ llmList.fallback.source }}
                </el-tag>
              </el-tooltip>
            </span>
            <div>
              <el-button size="small" @click="openRouting">默认与场景路由</el-button>
              <el-button size="small" @click="loadLlmModels">刷新</el-button>
              <el-button type="primary" size="small" @click="openLlmCreate">添加模型</el-button>
            </div>
          </div>

          <el-table v-loading="llmLoading" :data="llmList?.models ?? []" stripe size="small">
            <el-table-column prop="name" label="名称" min-width="130">
              <template #default="{ row }">
                {{ row.name }}
                <el-tag v-if="isDefault(row)" type="success" size="small" style="margin-left:4px;">默认</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="model_name" label="模型 ID" min-width="130" show-overflow-tooltip />
            <el-table-column prop="base_url" label="端点" min-width="200" show-overflow-tooltip />
            <el-table-column label="Key" width="130" align="center">
              <template #default="{ row }">
                <span class="mono">{{ row.api_key || '-' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="场景" min-width="140">
              <template #default="{ row }">
                <el-tag v-for="s in routedScenarios(row)" :key="s" size="small" type="warning" style="margin:0 2px 2px 0;">
                  {{ scenarioLabel(s) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="思考模式" width="90" align="center">
              <template #default="{ row }">
                <el-tag :type="row.thinking_disabled ? 'info' : 'danger'" size="small" effect="plain">
                  {{ row.thinking_disabled ? '已关闭' : '开启' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="80" align="center">
              <template #default="{ row }">
                <el-tag :type="row.enabled ? 'success' : 'info'" size="small">
                  {{ row.enabled ? '启用' : '停用' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="联通测试" width="170" align="center">
              <template #default="{ row }">
                <div class="test-cell">
                  <el-button size="small" :loading="llmTesting[row.id]" @click="handleTestLlm(row)">
                    {{ llmTestResults[row.id]?.success ? '重测' : '测试' }}
                  </el-button>
                  <template v-if="llmTestResults[row.id]">
                    <el-tag v-if="llmTestResults[row.id].success" type="success" size="small">
                      {{ llmTestResults[row.id].latency_ms }}ms
                    </el-tag>
                    <el-tooltip v-else :content="llmTestResults[row.id].error || ''" placement="top">
                      <el-tag type="danger" size="small">失败</el-tag>
                    </el-tooltip>
                  </template>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="130" align="center">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="openLlmEdit(row)">编辑</el-button>
                <el-button link type="danger" size="small" @click="removeLlmModel(row)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>

        <!-- Tab 2: 小模型接口 -->
        <el-tab-pane label="小模型接口" name="small">
          <div class="tab-header">
            <span class="total-label">共 {{ smTotal }} 个已部署小模型</span>
            <div>
              <el-button type="primary" size="small" @click="showSmDialog = true">添加模型</el-button>
              <el-button size="small" @click="loadSmModels">刷新</el-button>
            </div>
          </div>
          <el-table v-loading="smLoading" :data="smModels" stripe size="small">
            <el-table-column prop="id" label="模型ID" width="100" />
            <el-table-column prop="name" label="模型名称" min-width="140" />
            <el-table-column label="状态" width="80" align="center">
              <template #default="{ row }">
                <el-tag :type="smStatusType(row.status)" size="small">{{ row.status === 'online' ? '在线' : '离线' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="url" label="接口地址" width="220" show-overflow-tooltip />
            <el-table-column prop="method" label="方法" width="70" align="center" />
            <el-table-column label="输入参数" min-width="160">
              <template #default="{ row }">
                <el-tag v-for="p in (row.input_params as string[]).slice(0, 3)" :key="p" size="small" type="info" style="margin:0 2px 2px 0;">{{ p }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="last_check" label="最后检查" width="160" />
            <el-table-column label="联通测试" width="160" align="center">
              <template #default="{ row }">
                <div class="test-cell">
                  <el-button size="small" :loading="smTesting[row.id]" @click="handleTestSm(row)">
                    {{ smTestResults[row.id]?.success ? '重测' : '测试' }}
                  </el-button>
                  <template v-if="smTestResults[row.id]">
                    <el-tag v-if="smTestResults[row.id].success" type="success" size="small">
                      {{ smTestResults[row.id].latency_ms }}ms
                    </el-tag>
                    <el-tooltip v-else :content="smTestResults[row.id].error || ''" placement="top">
                      <el-tag type="danger" size="small">失败</el-tag>
                    </el-tooltip>
                  </template>
                </div>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>

        <!-- Tab 3: 算法模型 -->
        <el-tab-pane label="算法模型" name="ml">
          <div class="tab-header">
            <span class="total-label">共 {{ mlList?.total ?? 0 }} 个算法模型（供能效分析 / 运行诊断 / 健康评估调用）</span>
            <div>
              <el-button size="small" @click="loadMlModels">刷新</el-button>
              <el-button type="primary" size="small" @click="openMlCreate">登记模型</el-button>
            </div>
          </div>
          <el-table v-loading="mlLoading" :data="mlList?.models ?? []" stripe size="small">
            <el-table-column prop="name" label="模型名称" min-width="160" />
            <el-table-column label="算法类型" width="140" align="center">
              <template #default="{ row }">
                <el-tag size="small" type="info">{{ mlTypeLabel(row.model_type) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="target" label="适用对象" min-width="160" show-overflow-tooltip />
            <el-table-column prop="version" label="版本" width="80" align="center" />
            <el-table-column prop="file_path" label="权重文件" min-width="180" show-overflow-tooltip />
            <el-table-column label="状态" width="90" align="center">
              <template #default="{ row }">
                <el-tag :type="row.status === 'enabled' ? 'success' : 'info'" size="small">
                  {{ row.status === 'enabled' ? '启用' : '停用' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="160" align="center">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="openMlEdit(row)">编辑</el-button>
                <el-button link :type="row.status === 'enabled' ? 'warning' : 'success'" size="small" @click="toggleMlStatus(row)">
                  {{ row.status === 'enabled' ? '停用' : '启用' }}
                </el-button>
                <el-button link type="danger" size="small" @click="removeMlModel(row)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </el-card>

    <!-- LLM 模型编辑弹窗 -->
    <el-dialog v-model="showLlmDialog" :title="editingLlmId ? '编辑 LLM 模型' : '添加 LLM 模型'" width="560px">
      <el-form :model="llmForm" label-width="100px">
        <el-form-item label="名称" required>
          <el-input v-model="llmForm.name" placeholder="如 智谱 GLM / 本地 Qwen" />
        </el-form-item>
        <el-form-item label="端点地址" required>
          <el-input v-model="llmForm.base_url" placeholder="OpenAI 兼容端点，如 https://open.bigmodel.cn/api/paas/v4" />
        </el-form-item>
        <el-form-item label="API Key">
          <el-input v-model="llmForm.api_key" show-password
            :placeholder="editingLlmId ? '掩码显示，修改请粘贴完整 Key' : 'Bearer Key'" />
        </el-form-item>
        <el-form-item label="模型 ID" required>
          <el-input v-model="llmForm.model_name" placeholder="如 glm-5 / qwen2.5:72b / DeepSeek-R1" />
        </el-form-item>
        <el-form-item label="参数">
          <div class="param-row">
            <span class="param-label">温度</span>
            <el-input-number v-model="llmForm.temperature" :min="0" :max="2" :step="0.1" size="small" />
            <span class="param-label">max_tokens</span>
            <el-input-number v-model="llmForm.max_tokens" :min="256" :max="32000" :step="256" size="small" />
            <span class="param-label">超时(s)</span>
            <el-input-number v-model="llmForm.timeout" :min="10" :max="600" :step="10" size="small" />
          </div>
        </el-form-item>
        <el-form-item label="思考模式">
          <el-switch v-model="llmForm.thinking_disabled" active-text="关闭思考（推理模型建议）" inactive-text="开启" />
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="llmForm.enabled" />
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="llmForm.remark" type="textarea" :rows="2" placeholder="公网 API / 本地模型，用途说明等" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showLlmDialog = false">取消</el-button>
        <el-button type="primary" @click="saveLlmModel">保存</el-button>
      </template>
    </el-dialog>

    <!-- 路由配置弹窗 -->
    <el-dialog v-model="showRoutingDialog" title="默认模型与场景路由" width="480px">
      <el-form label-width="130px">
        <el-form-item label="默认模型">
          <el-select v-model="routingForm.default_model_id" clearable placeholder="未命中场景路由时使用" style="width:100%">
            <el-option v-for="m in llmList?.models.filter((m: LlmModelEntry) => m.enabled) ?? []" :key="m.id" :label="m.name" :value="m.id" />
          </el-select>
        </el-form-item>
        <el-form-item v-for="s in llmList?.scenarios ?? []" :key="s.key" :label="s.label">
          <el-select v-model="routingForm.scenario_routes[s.key]" clearable placeholder="跟随默认模型" style="width:100%">
            <el-option v-for="m in llmList?.models.filter((m: LlmModelEntry) => m.enabled) ?? []" :key="m.id" :label="m.name" :value="m.id" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showRoutingDialog = false">取消</el-button>
        <el-button type="primary" @click="saveRouting">保存</el-button>
      </template>
    </el-dialog>

    <!-- 小模型添加弹窗（迁自 ModelKnowledge） -->
    <el-dialog v-model="showSmDialog" title="添加小模型接口" width="520px">
      <el-form :model="smForm" label-width="90px">
        <el-form-item label="模型名称"><el-input v-model="smForm.name" placeholder="如 预警诊断模型" /></el-form-item>
        <el-form-item label="接口地址"><el-input v-model="smForm.url" placeholder="如 http://192.168.1.100:8001/api/warning" /></el-form-item>
        <el-form-item label="请求方法"><el-select v-model="smForm.method"><el-option label="POST" value="POST" /><el-option label="GET" value="GET" /></el-select></el-form-item>
        <el-form-item label="输入参数"><el-input v-model="smForm.input_params_text" placeholder="逗号分隔，如 unit_id, parameters" /></el-form-item>
        <el-form-item label="输出格式"><el-input v-model="smForm.output_format" placeholder="如 warning_list" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showSmDialog = false">取消</el-button>
        <el-button type="primary" @click="handleAddSm">添加</el-button>
      </template>
    </el-dialog>

    <!-- 算法模型编辑弹窗 -->
    <el-dialog v-model="showMlDialog" :title="editingMlId ? '编辑算法模型' : '登记算法模型'" width="560px">
      <el-form :model="mlForm" label-width="100px">
        <el-form-item label="模型名称" required>
          <el-input v-model="mlForm.name" placeholder="如 hd1_97 排气分散度检测" />
        </el-form-item>
        <el-form-item label="算法类型">
          <el-select v-model="mlForm.model_type" style="width:100%">
            <el-option v-for="t in mlList?.type_options ?? []" :key="t.key" :label="t.label" :value="t.key" />
          </el-select>
        </el-form-item>
        <el-form-item label="适用对象">
          <el-input v-model="mlForm.target" placeholder="如 GT-01 排气分散度 35 测点 / 压气机出口温度基准值" />
        </el-form-item>
        <el-form-item label="版本">
          <el-input v-model="mlForm.version" placeholder="如 v1.2" />
        </el-form-item>
        <el-form-item label="权重文件">
          <el-input v-model="mlForm.file_path" placeholder="权重文件路径（重训后更新）" />
        </el-form-item>
        <el-form-item label="状态">
          <el-radio-group v-model="mlForm.status">
            <el-radio value="enabled">启用</el-radio>
            <el-radio value="disabled">停用</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="mlForm.description" type="textarea" :rows="2" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showMlDialog = false">取消</el-button>
        <el-button type="primary" @click="saveMlModel">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.page-model-management { height: 100%; }
.mm-card { border-radius: 8px; height: 100%; }
.tab-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
  flex-wrap: wrap;
  gap: 8px;
}
.total-label { font-size: 13px; color: #606266; }
.test-cell { display: flex; align-items: center; gap: 6px; justify-content: center; }
.mono { font-family: monospace; font-size: 12px; }
.param-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.param-label { font-size: 13px; color: #606266; }
</style>
