<template>
  <div class="home">
    <h2>首页</h2>

    <!-- Health check card -->
    <el-card class="status-card" shadow="hover">
      <template #header>
        <span>后端服务状态</span>
      </template>
      <div v-if="healthLoading">检查中...</div>
      <div v-else-if="healthError" class="health-error">
        <el-tag type="danger">连接失败</el-tag>
        <p>{{ healthError }}</p>
      </div>
      <div v-else-if="healthData">
        <el-descriptions :column="2" border size="small">
          <el-descriptions-item label="状态">
            <el-tag type="success">{{ healthData.status }}</el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="应用">
            {{ healthData.app_name }}
          </el-descriptions-item>
          <el-descriptions-item label="版本">
            {{ healthData.version }}
          </el-descriptions-item>
          <el-descriptions-item label="环境">
            {{ healthData.environment }}
          </el-descriptions-item>
        </el-descriptions>
      </div>
    </el-card>

    <el-card class="info-card" shadow="hover">
      <template #header>
        <span>欢迎使用</span>
      </template>
      <p>鞋类ODM开发协同系统 — 当前为项目初始化阶段。</p>
      <p>业务模块正在开发中，敬请期待。</p>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { getHealth, type HealthStatus } from '@/api/health'

const healthData = ref<HealthStatus | null>(null)
const healthLoading = ref(true)
const healthError = ref('')

onMounted(async () => {
  try {
    healthData.value = await getHealth()
  } catch (e: any) {
    healthError.value = e?.message || '无法连接后端服务'
  } finally {
    healthLoading.value = false
  }
})
</script>

<style scoped>
.home {
  max-width: 800px;
}

.status-card,
.info-card {
  margin-bottom: 20px;
}

.health-error {
  color: #f56c6c;
}
</style>
