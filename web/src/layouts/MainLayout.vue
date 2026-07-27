<template>
  <el-container class="layout-container">
    <!-- Sidebar -->
    <el-aside width="220px" class="layout-aside">
      <div class="logo">
        <span>鞋类ODM协同系统</span>
      </div>
      <el-menu
        :default-active="activeMenu"
        router
        background-color="#304156"
        text-color="#bfcbd9"
        active-text-color="#409EFF"
      >
        <el-menu-item index="/">
          <el-icon><HomeFilled /></el-icon>
          <span>首页</span>
        </el-menu-item>
        <el-menu-item index="/customers">
          <el-icon><UserFilled /></el-icon>
          <span>客户资料</span>
        </el-menu-item>
        <el-menu-item index="/development">
          <el-icon><Document /></el-icon>
          <span>开发款</span>
        </el-menu-item>
        <el-menu-item index="/instructions">
          <el-icon><Tickets /></el-icon>
          <span>指令单</span>
        </el-menu-item>
        <el-menu-item index="/materials">
          <el-icon><Box /></el-icon>
          <span>材料</span>
        </el-menu-item>
        <el-menu-item index="/tasks">
          <el-icon><List /></el-icon>
          <span>部门任务</span>
        </el-menu-item>
        <el-menu-item index="/exceptions">
          <el-icon><WarningFilled /></el-icon>
          <span>异常</span>
        </el-menu-item>
        <el-menu-item index="/summary">
          <el-icon><DataAnalysis /></el-icon>
          <span>管理摘要</span>
        </el-menu-item>
      </el-menu>
    </el-aside>

    <!-- Main Content -->
    <el-container>
      <el-header class="layout-header">
        <div class="header-right">
          <el-button text @click="handleLogout" v-if="store.isLoggedIn">
            退出登录
          </el-button>
        </div>
      </el-header>
      <el-main class="layout-main">
        <router-view />
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAppStore } from '@/stores'
import { clearToken } from '@/api/client'

const route = useRoute()
const router = useRouter()
const store = useAppStore()

const activeMenu = computed(() => route.path)

function handleLogout() {
  clearToken()
  store.setLogout()
  router.push('/login')
}
</script>

<style scoped>
.layout-container {
  height: 100vh;
}

.layout-aside {
  background-color: #304156;
  overflow-y: auto;
}

.logo {
  height: 60px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  font-size: 16px;
  font-weight: bold;
  border-bottom: 1px solid rgba(255, 255, 255, 0.1);
}

.layout-header {
  background: #fff;
  border-bottom: 1px solid #e6e6e6;
  display: flex;
  align-items: center;
  justify-content: flex-end;
  padding: 0 20px;
}

.layout-main {
  background: #f0f2f5;
  padding: 20px;
  overflow-y: auto;
}
</style>
