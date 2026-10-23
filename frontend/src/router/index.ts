// ============================================================
// Vue Router — 路由配置 + 认证守卫
// v2.0 导航结构：10 个一级菜单 + 二级菜单（PRD v2.0）
// ============================================================

import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { isAuthenticated, fetchCurrentUser } from '../stores/auth'

const routes: RouteRecordRaw[] = [
  {
    path: '/login',
    name: 'Login',
    component: () => import('../views/Login.vue'),
    meta: { title: '登录', public: true },
  },

  // ── 一、首页 ──
  {
    path: '/',
    name: 'Home',
    component: () => import('../views/HomePage.vue'),
    meta: { title: '首页' },
  },

  // ── 二、在线监测 ──
  {
    path: '/monitor',
    redirect: '/monitor/global',
    meta: { title: '在线监测' },
  },
  {
    path: '/monitor/global',
    name: 'MonitorGlobal',
    component: () => import('../views/EfficiencyMonitor.vue'),
    meta: { title: '全局' },
  },
  {
    path: '/monitor/compressor',
    name: 'MonitorCompressor',
    component: () => import('../views/ComponentMonitor.vue'),
    props: { component: 'compressor' },
    meta: { title: '压气机' },
  },
  {
    path: '/monitor/combustion',
    name: 'MonitorCombustion',
    component: () => import('../views/ComponentMonitor.vue'),
    props: { component: 'combustion' },
    meta: { title: '燃烧室' },
  },
  {
    path: '/monitor/turbine',
    name: 'MonitorTurbine',
    component: () => import('../views/ComponentMonitor.vue'),
    props: { component: 'turbine' },
    meta: { title: '透平' },
  },
  {
    path: '/monitor/generator',
    name: 'MonitorGenerator',
    component: () => import('../views/ComponentMonitor.vue'),
    props: { component: 'generator' },
    meta: { title: '发电机' },
  },
  {
    path: '/monitor/auxiliary',
    name: 'MonitorAuxiliary',
    component: () => import('../views/ComponentMonitor.vue'),
    props: { component: 'auxiliary' },
    meta: { title: '辅机' },
  },

  // ── 三、能效智能分析 ──
  {
    path: '/energy',
    redirect: '/energy/realtime',
    meta: { title: '能效智能分析' },
  },
  {
    path: '/energy/realtime',
    name: 'RealtimeLoss',
    component: () => import('../views/LossAnalysis.vue'),
    meta: { title: '实时耗差分析' },
  },
  {
    path: '/energy/daily',
    name: 'DailyLoss',
    component: () => import('../views/DailyLossAnalysis.vue'),
    meta: { title: '每日耗差' },
  },
  {
    path: '/energy/history',
    name: 'HistoryLoss',
    component: () => import('../views/HistoryLossAnalysis.vue'),
    meta: { title: '历史耗差' },
  },
  {
    path: '/energy/root-cause',
    name: 'LossRootCause',
    component: () => import('../views/RootCauseDiagnosis.vue'),
    meta: { title: '耗差根因分析' },
  },

  // ── 四、运行诊断 ──
  {
    path: '/diagnosis',
    redirect: '/diagnosis/warning',
    meta: { title: '运行诊断' },
  },
  {
    path: '/diagnosis/supervision',
    name: 'OperationSupervision',
    component: () => import('../views/OperationSupervision.vue'),
    meta: { title: '运行监督' },
  },
  {
    path: '/diagnosis/warning',
    name: 'WarningDetail',
    component: () => import('../views/WarningManagement.vue'),
    meta: { title: '告警详情' },
  },
  {
    path: '/diagnosis/anomaly-root-cause',
    name: 'AnomalyRootCause',
    component: () => import('../views/AnomalyRootCause.vue'),
    meta: { title: '异动根因分析' },
  },

  // ── 五、健康评估（占位） ──
  {
    path: '/health',
    name: 'HealthAssessment',
    component: () => import('../views/PlaceholderPage.vue'),
    props: { title: '健康评估', description: '设备健康度评分与劣化趋势预测，功能规划中。' },
    meta: { title: '健康评估' },
  },

  // ── 六、调度管理 ──
  {
    path: '/schedule',
    name: 'ScheduleManagement',
    component: () => import('../views/ScheduleManagement.vue'),
    meta: { title: '调度管理' },
  },

  // ── 七、知识库 ──
  {
    path: '/knowledge',
    redirect: '/knowledge/wiki',
    meta: { title: '知识库' },
  },
  {
    path: '/knowledge/wiki',
    name: 'KnowledgeWiki',
    component: () => import('../views/ModelKnowledge.vue'),
    props: { section: 'wiki' },
    meta: { title: 'wiki知识库' },
  },
  {
    path: '/knowledge/vector',
    name: 'KnowledgeVector',
    component: () => import('../views/ModelKnowledge.vue'),
    props: { section: 'vector' },
    meta: { title: '向量知识库' },
  },
  {
    path: '/knowledge/causal',
    name: 'KnowledgeCausal',
    component: () => import('../views/ModelKnowledge.vue'),
    props: { section: 'causal' },
    meta: { title: '因果图' },
  },

  // ── 八、模型与技能管理（仅超级管理员） ──
  {
    path: '/models',
    redirect: '/models/manage',
    meta: { title: '模型与技能管理', roles: ['admin'] },
  },
  {
    path: '/models/manage',
    name: 'ModelManagement',
    component: () => import('../views/ModelManagement.vue'),
    meta: { title: '模型管理', roles: ['admin'] },
  },
  {
    path: '/models/skills',
    name: 'SkillManagement',
    component: () => import('../views/SkillManagement.vue'),
    meta: { title: '技能管理', roles: ['admin'] },
  },
  {
    path: '/models/workflow',
    name: 'WorkflowEditor',
    component: () => import('../views/WorkflowEditor.vue'),
    meta: { title: '工作流', roles: ['admin'] },
  },

  // ── 九、扩展功能（仅超级管理员） ──
  {
    path: '/extensions',
    redirect: '/extensions/data-import',
    meta: { title: '扩展功能', roles: ['admin'] },
  },
  {
    path: '/extensions/data-import',
    name: 'DataImport',
    component: () => import('../views/DataImport.vue'),
    meta: { title: '数据导入', roles: ['admin'] },
  },
  {
    path: '/extensions/dictionary',
    name: 'DataDictionary',
    component: () => import('../views/DataDictionary.vue'),
    meta: { title: '数据字典', roles: ['admin'] },
  },
  {
    path: '/extensions/historical',
    name: 'HistoricalData',
    component: () => import('../views/HistoricalData.vue'),
    meta: { title: '历史分析', roles: ['admin'] },
  },
  {
    path: '/extensions/api-management',
    name: 'ApiManagement',
    component: () => import('../views/InterfaceManagement.vue'),
    meta: { title: '接口管理', roles: ['admin'] },
  },

  // ── 十、系统管理 ──
  {
    path: '/system',
    redirect: '/system/users',
    meta: { title: '系统管理', roles: ['admin'] },
  },
  {
    path: '/system/users',
    name: 'UserManagement',
    component: () => import('../views/UserManagement.vue'),
    meta: { title: '用户管理', roles: ['admin'] },
  },
  {
    path: '/system/organizations',
    name: 'OrganizationManagement',
    component: () => import('../views/OrganizationManagement.vue'),
    meta: { title: '组织管理', roles: ['admin'] },
  },

  // ── 旧路径兼容重定向（v1 扁平菜单 → v2 层级菜单） ──
  { path: '/efficiency', redirect: '/monitor/global' },
  { path: '/loss', redirect: '/energy/realtime' },
  { path: '/root-cause', redirect: '/energy/root-cause' },
  { path: '/warning', redirect: '/diagnosis/warning' },
  { path: '/optimization', redirect: '/' },
  { path: '/skills', redirect: '/models/skills' },
  { path: '/workflow', redirect: '/models/workflow' },
  { path: '/data-import', redirect: '/extensions/data-import' },
  { path: '/historical', redirect: '/extensions/historical' },
  { path: '/dictionary', redirect: '/extensions/dictionary' },
  { path: '/users', redirect: '/system/users' },
  { path: '/organizations', redirect: '/system/organizations' },

  // 兜底
  { path: '/:pathMatch(.*)*', redirect: '/' },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

// 角色守卫：meta.roles 不含当前用户角色时拦截
import { currentUser } from '../stores/auth'

// 认证守卫
let userFetched = false

router.beforeEach(async (to) => {
  const title = (to.meta.title as string) ?? '燃气轮机运行优化智能体'
  document.title = `${title} - 燃气轮机运行优化智能体`

  // 公开路由直接放行
  if (to.meta.public) {
    // 已登录用户访问登录页 → 跳转首页
    if (to.path === '/login' && isAuthenticated()) {
      return { path: '/' }
    }
    return true
  }

  // 未认证 → 跳转登录
  if (!isAuthenticated()) {
    return { path: '/login', query: { redirect: to.fullPath } }
  }

  // 首次进入获取用户信息
  if (!userFetched) {
    const user = await fetchCurrentUser()
    userFetched = true
    if (!user) {
      return { path: '/login', query: { redirect: to.fullPath } }
    }
  }

  // 角色检查（meta.roles 为空数组或未定义表示所有角色可见）
  const roles = to.meta.roles as string[] | undefined
  if (roles && roles.length > 0) {
    const role = currentUser()?.role || 'viewer'
    if (!roles.includes(role)) {
      return { path: '/' }
    }
  }

  return true
})

export default router
