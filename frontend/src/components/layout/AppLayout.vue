<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import ChatSidebar from './ChatSidebar.vue'
import {
  HomeFilled,
  Monitor,
  DataAnalysis,
  Connection,
  Odometer,
  SetUp,
  Bell,
  Timer,
  Collection,
  ChatDotSquare,
  User,
  Setting,
  SwitchButton,
  FolderOpened,
  DArrowLeft,
  DArrowRight,
} from '@element-plus/icons-vue'
import { currentUser, logout } from '../../stores/auth'

const route = useRoute()
const router = useRouter()
const chatVisible = ref(false)
const isCollapsed = ref(false)

// v2.0 导航：10 个一级菜单 + 二级菜单（PRD v2.0）
interface MenuItem {
  index: string            // 一级：路由路径或分组前缀；无 children 时直接跳转
  icon: unknown
  title: string
  roles: string[]          // 为空表示所有角色可见
  children?: { index: string; title: string }[]
}

const allMenuItems: MenuItem[] = [
  { index: '/', icon: HomeFilled, title: '首页', roles: [] },
  {
    index: '/monitor', icon: Monitor, title: '在线监测', roles: [],
    children: [
      { index: '/monitor/global', title: '全局' },
      { index: '/monitor/compressor', title: '压气机' },
      { index: '/monitor/combustion', title: '燃烧室' },
      { index: '/monitor/turbine', title: '透平' },
      { index: '/monitor/generator', title: '发电机' },
      { index: '/monitor/auxiliary', title: '辅机' },
    ],
  },
  {
    index: '/energy', icon: DataAnalysis, title: '能效智能分析', roles: [],
    children: [
      { index: '/energy/realtime', title: '实时耗差分析' },
      { index: '/energy/daily', title: '每日耗差' },
      { index: '/energy/history', title: '历史耗差' },
      { index: '/energy/root-cause', title: '耗差根因分析' },
    ],
  },
  {
    index: '/diagnosis', icon: Connection, title: '运行诊断', roles: [],
    children: [
      { index: '/diagnosis/supervision', title: '运行监督' },
      { index: '/diagnosis/warning', title: '告警详情' },
      { index: '/diagnosis/anomaly-root-cause', title: '异动根因分析' },
    ],
  },
  { index: '/health', icon: Odometer, title: '健康评估', roles: [] },
  { index: '/schedule', icon: Timer, title: '调度管理', roles: [] },
  {
    index: '/knowledge', icon: Collection, title: '知识库', roles: [],
    children: [
      { index: '/knowledge/wiki', title: 'wiki知识库' },
      { index: '/knowledge/vector', title: '向量知识库' },
      { index: '/knowledge/causal', title: '因果图' },
    ],
  },
  {
    index: '/models', icon: SetUp, title: '模型与技能管理', roles: ['admin'],
    children: [
      { index: '/models/manage', title: '模型管理' },
      { index: '/models/skills', title: '技能管理' },
      { index: '/models/workflow', title: '工作流' },
    ],
  },
  {
    index: '/extensions', icon: FolderOpened, title: '扩展功能', roles: ['admin'],
    children: [
      { index: '/extensions/data-import', title: '数据导入' },
      { index: '/extensions/dictionary', title: '数据字典' },
      { index: '/extensions/historical', title: '历史分析' },
      { index: '/extensions/api-management', title: '接口管理' },
    ],
  },
  {
    index: '/system', icon: Setting, title: '系统管理', roles: ['admin'],
    children: [
      { index: '/system/organizations', title: '组织管理' },
      { index: '/system/users', title: '用户管理' },
    ],
  },
]

// 根据角色过滤菜单
const menuItems = computed(() => {
  const user = currentUser()
  const role = user?.role || 'viewer'
  return allMenuItems.filter(item => {
    if (item.roles.length === 0) return true
    return item.roles.includes(role)
  })
})

// 当前激活的一级菜单组（按路由前缀匹配）
const activeGroup = computed(() => {
  const p = route.path
  for (const item of allMenuItems) {
    if (item.children && p.startsWith(item.index)) return item
  }
  return null
})

// 左侧一级菜单激活项：有组用组 index，无组用路由本身
const activeMenu = computed(() => activeGroup.value?.index ?? route.path)

// 横向二级菜单：当前一级组的子菜单（厂字形布局的"横"）
const subMenuItems = computed(() => activeGroup.value?.children ?? [])

// 顶部标题：系统名 + 当前一级模块名（双段式展示）
const headerModule = computed(() => {
  if (activeGroup.value) return activeGroup.value.title
  return allMenuItems.find(i => i.index === route.path)?.title ?? ''
})

const displayName = computed(() => {
  const user = currentUser()
  return user?.display_name || user?.username || '用户'
})

function handleSelect(index: string) {
  router.push(index)
}

function toggleChat() {
  chatVisible.value = !chatVisible.value
}

function toggleCollapse() {
  isCollapsed.value = !isCollapsed.value
}

function handleLogout() {
  logout()
  router.push('/login')
}

function handleChangePassword() {
  router.push('/change-password')
}

// ---- 统一告警中心 ----
import { getWarningCenter, type WarningCenterItem } from '../../api'

const alertCenter = ref<{ total: number; active_total: number; by_source: { key: string; label: string; category: string; count: number; available: boolean }[]; items: WarningCenterItem[] } | null>(null)
const alertVisible = ref(false)
const alertFilter = ref('all')
let alertTimer: number | undefined
const lastReadAt = ref(Number(localStorage.getItem('alertCenterLastRead') || 0))

async function loadAlertCenter() {
  try {
    const res = await getWarningCenter()
    // 已读基线为空时（首次使用）以本次生成时间为准，避免首屏全量角标
    if (!lastReadAt.value) {
      lastReadAt.value = Math.floor(new Date(res.generated_at).getTime() / 1000) || res.server_now
      localStorage.setItem('alertCenterLastRead', String(lastReadAt.value))
    }
    alertCenter.value = res
  } catch { /* ignore */ }
}

const unreadCount = computed(() => {
  const c = alertCenter.value
  if (!c || !lastReadAt.value) return 0
  return c.items.filter(i => i.status === 'active'
    && Math.floor(new Date(i.time.replace(' ', 'T')).getTime() / 1000) > lastReadAt.value).length
})

function handleAlertOpen() {
  lastReadAt.value = Math.floor(Date.now() / 1000)
  localStorage.setItem('alertCenterLastRead', String(lastReadAt.value))
  loadAlertCenter()
}

function goAlert(item: WarningCenterItem) {
  alertVisible.value = false
  router.push(item.link)
}

const filteredAlerts = computed(() => {
  const items = alertCenter.value?.items ?? []
  return alertFilter.value === 'all' ? items : items.filter(i => i.source === alertFilter.value)
})

const levelColor = (lv: string) =>
  lv === 'high' ? '#f56c6c' : lv === 'medium' ? '#e6a23c' : '#909399'

onMounted(() => {
  loadAlertCenter()
  alertTimer = window.setInterval(loadAlertCenter, 60000)
})
onUnmounted(() => { if (alertTimer) window.clearInterval(alertTimer) })
</script>

<template>
  <el-container class="app-layout">
    <!-- 左侧边栏：一级菜单（厂字形布局的"撇"，支持折叠收起） -->
    <el-aside :width="isCollapsed ? '64px' : '200px'" class="layout-aside">
      <div class="logo-area">
        <svg viewBox="0 0 32 32" width="26" height="26" class="logo-icon">
          <circle cx="16" cy="16" r="14" fill="#409eff" opacity="0.15" />
          <path d="M16 6 L22 14 L16 26 L10 14 Z" fill="#409eff" />
          <circle cx="16" cy="14" r="3" fill="#fff" />
        </svg>
        <span v-show="!isCollapsed" class="logo-text">燃气轮机运行优化</span>
      </div>
      <el-menu
        :default-active="activeMenu"
        :collapse="isCollapsed"
        :collapse-transition="true"
        class="sidebar-menu"
        background-color="#001529"
        text-color="#ffffffb3"
        active-text-color="#409eff"
        router
        @select="handleSelect"
      >
        <el-menu-item v-for="item in menuItems" :key="item.index" :index="item.index">
          <el-icon><component :is="item.icon" /></el-icon>
          <template #title>{{ item.title }}</template>
        </el-menu-item>
      </el-menu>
      <div class="collapse-btn" @click="toggleCollapse">
        <el-icon :size="16">
          <component :is="isCollapsed ? DArrowRight : DArrowLeft" />
        </el-icon>
        <span v-show="!isCollapsed" class="collapse-text">收起菜单</span>
      </div>
    </el-aside>

    <!-- 右侧区域 -->
    <el-container class="layout-main-area">
      <!-- 顶部 Header（系统名 + 模块名 + 右上角操作按钮，强制单行） -->
      <el-header class="layout-header" height="52px">
        <div class="header-title">
          <span class="title-system">燃气轮机运行优化智能体</span>
          <template v-if="headerModule">
            <span class="title-sep">/</span>
            <span class="title-module">{{ headerModule }}</span>
          </template>
        </div>
        <div class="header-right">
          <!-- 统一告警中心：跨模块告警聚合 -->
          <el-popover placement="bottom-end" :width="440" trigger="click"
            popper-class="alert-center-popper" v-model:visible="alertVisible"
            @show="handleAlertOpen">
            <template #reference>
              <el-badge :value="unreadCount" :hidden="unreadCount === 0" :max="99"
                class="header-badge">
                <el-button :type="alertVisible ? 'primary' : 'default'" :icon="Bell"
                  circle size="small" />
              </el-badge>
            </template>
            <div class="alert-center">
              <div class="ac-head">
                <span class="ac-title">统一告警中心</span>
                <span class="ac-total">活跃 {{ alertCenter?.active_total ?? 0 }} / 共 {{ alertCenter?.total ?? 0 }} 条</span>
              </div>
              <div class="ac-sources">
                <el-tag size="small" :type="alertFilter === 'all' ? 'primary' : 'info'"
                  effect="plain" class="ac-src-tag" @click="alertFilter = 'all'">全部</el-tag>
                <el-tag v-for="s in alertCenter?.by_source ?? []" :key="s.key" size="small"
                  :type="alertFilter === s.key ? 'primary' : 'info'" effect="plain"
                  class="ac-src-tag" @click="alertFilter = s.key">
                  {{ s.label }}<span v-if="s.count" class="ac-count">{{ s.count }}</span>
                  <span v-if="!s.available" class="ac-reserved">预留</span>
                </el-tag>
              </div>
              <div class="ac-list">
                <div v-if="filteredAlerts.length === 0" class="ac-empty">暂无告警</div>
                <div v-for="item in filteredAlerts.slice(0, 30)" :key="item.id"
                  class="ac-item" @click="goAlert(item)">
                  <span class="ac-dot" :style="{ backgroundColor: levelColor(item.level) }" />
                  <div class="ac-body">
                    <div class="ac-line1">
                      <span class="ac-item-title">{{ item.title }}</span>
                      <el-tag size="small" :type="item.status === 'active' ? 'danger' : 'info'">
                        {{ item.status === 'active' ? '活跃' : '已恢复' }}
                      </el-tag>
                    </div>
                    <div class="ac-line2">
                      <span class="ac-src">{{ item.source_label }} · {{ item.category }}</span>
                      <span class="ac-time">{{ item.time.slice(5, 16) }}</span>
                    </div>
                    <div v-if="item.detail" class="ac-detail">{{ item.detail }}</div>
                  </div>
                </div>
              </div>
              <div class="ac-foot">点击告警跳转对应模块 · 健康评估 / 调度管理来源预留</div>
            </div>
          </el-popover>
          <el-tooltip content="智能助手" placement="bottom" :show-after="300">
            <el-button
              :type="chatVisible ? 'primary' : 'default'"
              :icon="ChatDotSquare"
              circle
              size="small"
              @click="toggleChat"
            />
          </el-tooltip>
          <!-- 用户下拉菜单 -->
          <el-dropdown trigger="click" @command="(cmd: string) => {
            if (cmd === 'logout') handleLogout()
            else if (cmd === 'password') handleChangePassword()
          }">
            <el-button circle size="small" :icon="User" />
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item disabled>
                  <span style="font-weight: 600;">{{ displayName }}</span>
                </el-dropdown-item>
                <el-dropdown-item divided command="password" :icon="Setting">
                  修改密码
                </el-dropdown-item>
                <el-dropdown-item command="logout" :icon="SwitchButton">
                  退出登录
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </el-header>

      <!-- 横向二级菜单条（厂字形布局的"横"，仅当前一级组有子菜单时显示） -->
      <div v-if="subMenuItems.length" class="submenu-bar">
        <el-menu
          :default-active="route.path"
          class="submenu-menu"
          mode="horizontal"
          :ellipsis="false"
          router
          @select="handleSelect"
        >
          <el-menu-item
            v-for="child in subMenuItems"
            :key="child.index"
            :index="child.index"
          >
            {{ child.title }}
          </el-menu-item>
        </el-menu>
      </div>

      <!-- 内容 + 对话面板 -->
      <el-container class="layout-content-wrapper">
        <el-main class="layout-main">
          <router-view />
        </el-main>
        <ChatSidebar :visible="chatVisible" />
      </el-container>
    </el-container>
  </el-container>
</template>

<style>
/* 统一告警中心（popover teleport 到 body，需全局样式） */
.alert-center { display: flex; flex-direction: column; max-height: 460px; }
.ac-head { display: flex; align-items: center; justify-content: space-between; padding: 2px 2px 8px; }
.ac-title { font-weight: 600; font-size: 14px; }
.ac-total { font-size: 12px; color: #909399; }
.ac-sources { display: flex; flex-wrap: wrap; gap: 4px; padding-bottom: 8px; border-bottom: 1px solid #ebeef5; }
.ac-src-tag { cursor: pointer; }
.ac-count { margin-left: 4px; font-weight: 600; }
.ac-reserved { margin-left: 4px; font-size: 10px; opacity: 0.6; }
.ac-list { flex: 1; overflow-y: auto; }
.ac-empty { padding: 32px 0; text-align: center; color: #909399; font-size: 13px; }
.ac-item { display: flex; gap: 8px; padding: 8px 6px; border-bottom: 1px solid #f2f4f7; cursor: pointer; }
.ac-item:hover { background: #f5f7fa; }
.ac-dot { width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; margin-top: 6px; }
.ac-body { flex: 1; min-width: 0; }
.ac-line1 { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.ac-item-title { font-size: 13px; font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ac-line2 { display: flex; align-items: center; justify-content: space-between; margin-top: 2px; }
.ac-src { font-size: 12px; color: #909399; }
.ac-time { font-size: 12px; color: #c0c4cc; }
.ac-detail { font-size: 12px; color: #606266; margin-top: 2px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ac-foot { padding-top: 8px; border-top: 1px solid #ebeef5; font-size: 11px; color: #c0c4cc; text-align: center; }
</style>

<style scoped>
.app-layout {
  height: 100vh;
  width: 100vw;
}

/* ── 左侧：一级菜单（可折叠） ── */
.layout-aside {
  background: #001529;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  transition: width 0.3s;
}

.logo-area {
  height: 50px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 0 12px;
  border-bottom: 1px solid #ffffff1a;
  flex-shrink: 0;
  overflow: hidden;
}

.logo-text {
  color: #fff;
  font-size: 14px;
  font-weight: 600;
  white-space: nowrap;
}

.sidebar-menu {
  flex: 1;
  border-right: none;
  overflow-y: auto;
  overflow-x: hidden;
}

.sidebar-menu:not(.el-menu--collapse) {
  width: 200px;
}

/* 折叠/展开按钮 */
.collapse-btn {
  height: 40px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  cursor: pointer;
  color: #ffffffb3;
  border-top: 1px solid #ffffff1a;
  flex-shrink: 0;
  transition: color 0.2s;
  overflow: hidden;
  white-space: nowrap;
}

.collapse-btn:hover {
  color: #409eff;
}

.collapse-text {
  font-size: 12px;
}

/* ── 右侧区域 ── */
.layout-main-area {
  flex-direction: column;
  overflow: hidden;
}

/* ── 顶部 Header：强制单行，按钮组固定右上角 ── */
.layout-header {
  background: #fff;
  border-bottom: 1px solid #e4e7ed;
  display: flex;
  flex-wrap: nowrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 0 16px;
  flex-shrink: 0;
}

/* 双段式标题：系统名（弱化）+ 模块名（加重），超宽省略 */
.header-title {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  flex: 1;
  white-space: nowrap;
  overflow: hidden;
}

.title-system {
  font-size: 14px;
  font-weight: 400;
  color: #909399;
  flex-shrink: 0;
}

.title-sep {
  color: #dcdfe6;
  font-size: 13px;
  flex-shrink: 0;
}

.title-module {
  font-size: 15px;
  font-weight: 600;
  color: #303133;
  overflow: hidden;
  text-overflow: ellipsis;
}

/* 右上角按钮组：胶囊容器，永不换行 */
.header-right {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
  white-space: nowrap;
  background: #f5f7fa;
  border-radius: 999px;
  padding: 4px 8px;
}

.header-right :deep(.el-button) {
  margin: 0;
}

.header-badge {
  display: inline-flex;
}

/* ── 横向二级菜单条 ── */
.submenu-bar {
  background: #fff;
  border-bottom: 1px solid #e4e7ed;
  padding: 0 12px;
  flex-shrink: 0;
}

.submenu-menu {
  border-bottom: none;
}

.submenu-menu :deep(.el-menu-item) {
  height: 42px;
  line-height: 42px;
  padding: 0 16px;
  font-size: 13px;
}

.layout-content-wrapper {
  overflow: hidden;
}

.layout-main {
  flex: 1;
  overflow-y: auto;
  background: #f0f2f5;
  padding: 16px;
}
</style>
