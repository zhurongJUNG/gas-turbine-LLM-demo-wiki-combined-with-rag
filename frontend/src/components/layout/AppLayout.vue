<script setup lang="ts">
import { ref, computed } from 'vue'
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
          <el-tooltip content="告警中心" placement="bottom" :show-after="300">
            <el-badge :value="0" :hidden="true" class="header-badge">
              <el-button :icon="Bell" circle size="small" />
            </el-badge>
          </el-tooltip>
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
