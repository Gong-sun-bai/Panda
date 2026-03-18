<template>
  <el-container class="layout-container">
    <!-- Sidebar -->
    <el-aside :width="isCollapse ? '64px' : '220px'" class="layout-aside">
      <div class="sidebar-header" @click="$router.push('/dashboard')">
        <span class="sidebar-logo">🐼</span>
        <span v-show="!isCollapse" class="sidebar-title">熊猫检测系统</span>
      </div>
      <el-menu
        :default-active="$route.path"
        :collapse="isCollapse"
        :collapse-transition="false"
        router
        background-color="#1d1e26"
        text-color="#bfcbd9"
        active-text-color="#409eff"
        class="sidebar-menu"
      >
        <el-menu-item v-for="item in menuItems" :key="item.path" :index="item.path">
          <el-icon><component :is="item.icon" /></el-icon>
          <template #title>{{ item.title }}</template>
        </el-menu-item>
      </el-menu>
      <div class="sidebar-collapse-btn" @click="isCollapse = !isCollapse">
        <el-icon><Fold v-if="!isCollapse" /><Expand v-else /></el-icon>
      </div>
    </el-aside>

    <!-- Main -->
    <el-container>
      <!-- Header -->
      <el-header class="layout-header">
        <div class="header-left">
          <span class="header-breadcrumb">{{ currentTitle }}</span>
        </div>
        <div class="header-right">
          <el-badge :value="unreadAlerts" :hidden="unreadAlerts === 0" class="header-alert-badge">
            <el-button text @click="$router.push('/alerts')">
              <el-icon :size="20"><Bell /></el-icon>
            </el-button>
          </el-badge>
          <el-dropdown @command="handleCommand">
            <span class="header-user">
              <el-avatar :size="32" style="background: #409eff;">{{ username.charAt(0).toUpperCase() }}</el-avatar>
              <span class="header-username">{{ username }}</span>
              <el-icon><ArrowDown /></el-icon>
            </span>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="reset-system">恢复初始状态</el-dropdown-item>
                <el-dropdown-item command="logout">退出登录</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </el-header>

      <!-- Content -->
      <el-main class="layout-main">
        <router-view v-slot="{ Component }">
          <transition name="fade" mode="out-in">
            <component :is="Component" />
          </transition>
        </router-view>
      </el-main>
    </el-container>
  </el-container>

  <el-dialog v-model="showResetDialog" title="恢复系统初始状态" width="460px">
    <el-alert
      type="warning"
      show-icon
      :closable="false"
      title="该操作会清空系统中的检测任务、进食记录、进料记录与预警数据。"
    />
    <div class="reset-dialog-body">
      <p>初始化后会重新创建数据表，并恢复默认库存配置，适合调试时回到干净环境。</p>
      <el-checkbox v-model="resetCleanArtifacts">
        同时清空上传视频和结果视频文件
      </el-checkbox>
    </div>
    <template #footer>
      <el-button @click="showResetDialog = false">取消</el-button>
      <el-button type="danger" :loading="resetLoading" @click="handleResetSystem">
        确认初始化
      </el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { getUnreadCount } from '../api/alerts'
import { resetSystem } from '../api/system'

const route = useRoute()
const router = useRouter()
const isCollapse = ref(false)
const unreadAlerts = ref(0)
const username = ref(localStorage.getItem('panda_user') || 'admin')
const showResetDialog = ref(false)
const resetCleanArtifacts = ref(true)
const resetLoading = ref(false)

const menuItems = [
  { path: '/dashboard', title: '仪表盘', icon: 'Odometer' },
  { path: '/monitor', title: '实时监控', icon: 'Monitor' },
  { path: '/upload', title: '视频检测', icon: 'VideoCamera' },
  { path: '/analysis', title: '数据分析', icon: 'DataAnalysis' },
  { path: '/feed-supply', title: '进料管理', icon: 'Box' },
  { path: '/alerts', title: '预警中心', icon: 'Bell' },
]

const currentTitle = computed(() => {
  const item = menuItems.find((m) => m.path === route.path)
  return item ? item.title : ''
})

function handleCommand(cmd) {
  if (cmd === 'reset-system') {
    resetCleanArtifacts.value = true
    showResetDialog.value = true
    return
  }

  if (cmd === 'logout') {
    localStorage.removeItem('panda_token')
    localStorage.removeItem('panda_user')
    router.push('/login')
  }
}

async function handleResetSystem() {
  resetLoading.value = true
  try {
    const res = await resetSystem({
      clean_artifacts: resetCleanArtifacts.value,
    })
    showResetDialog.value = false
    ElMessage.success(res.data.message || '系统已恢复初始状态')
    await router.replace('/dashboard')
    window.location.reload()
  } catch (err) {
    ElMessage.error(err.response?.data?.detail || '初始化失败')
  } finally {
    resetLoading.value = false
  }
}

async function fetchUnread() {
  try {
    const res = await getUnreadCount()
    unreadAlerts.value = res.data.count || 0
  } catch { /* ignore */ }
}

onMounted(() => {
  fetchUnread()
  setInterval(fetchUnread, 60000)
})
</script>

<style scoped>
.layout-container {
  height: 100vh;
}

/* ── Sidebar ── */
.layout-aside {
  background: #1d1e26;
  display: flex;
  flex-direction: column;
  transition: width 0.3s ease;
  overflow: hidden;
}
.sidebar-header {
  height: 60px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  cursor: pointer;
  border-bottom: 1px solid rgba(255,255,255,0.06);
  flex-shrink: 0;
}
.sidebar-logo {
  font-size: 28px;
}
.sidebar-title {
  color: #fff;
  font-size: 15px;
  font-weight: 600;
  white-space: nowrap;
}
.sidebar-menu {
  flex: 1;
  border-right: none;
  overflow-y: auto;
}
.sidebar-menu :deep(.el-menu-item) {
  height: 50px;
  line-height: 50px;
  margin: 4px 8px;
  border-radius: 8px;
}
.sidebar-menu :deep(.el-menu-item.is-active) {
  background: rgba(64, 158, 255, 0.15) !important;
}
.sidebar-menu :deep(.el-menu-item:hover) {
  background: rgba(255,255,255,0.05) !important;
}
.sidebar-collapse-btn {
  height: 44px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #bfcbd9;
  cursor: pointer;
  border-top: 1px solid rgba(255,255,255,0.06);
  flex-shrink: 0;
  transition: background 0.2s;
}
.sidebar-collapse-btn:hover {
  background: rgba(255,255,255,0.05);
}

/* ── Header ── */
.layout-header {
  height: 60px;
  background: #fff;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 24px;
  box-shadow: 0 1px 4px rgba(0,0,0,0.04);
  z-index: 10;
}
.header-breadcrumb {
  font-size: 17px;
  font-weight: 600;
  color: #303133;
}
.header-right {
  display: flex;
  align-items: center;
  gap: 16px;
}
.header-user {
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
}
.header-username {
  font-size: 14px;
  color: #606266;
}

/* ── Main ── */
.layout-main {
  padding: 20px;
  background: var(--panda-bg);
  overflow-y: auto;
}
.reset-dialog-body {
  margin-top: 16px;
  color: #606266;
  line-height: 1.7;
}
.reset-dialog-body p {
  margin: 0 0 14px;
}
</style>
