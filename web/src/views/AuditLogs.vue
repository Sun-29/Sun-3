<template>
  <div class="audit-logs">
    <h2>审计日志</h2>

    <!-- Filters -->
    <el-card class="filter-card" shadow="never">
      <el-form :inline="true" :model="filters">
        <el-form-item label="操作类型">
          <el-select v-model="filters.action" placeholder="全部" clearable style="width: 160px">
            <el-option label="登录成功" value="LOGIN_SUCCESS" />
            <el-option label="登录失败" value="LOGIN_FAILED" />
            <el-option label="退出登录" value="LOGOUT" />
            <el-option label="修改密码" value="PASSWORD_CHANGED" />
            <el-option label="创建用户" value="USER_CREATED" />
            <el-option label="更新用户" value="USER_UPDATED" />
            <el-option label="启用用户" value="USER_ACTIVATED" />
            <el-option label="停用用户" value="USER_DEACTIVATED" />
            <el-option label="角色变更" value="USER_ROLE_CHANGED" />
            <el-option label="重置密码" value="USER_PASSWORD_RESET" />
            <el-option label="令牌复用" value="REFRESH_TOKEN_REUSED" />
            <el-option label="令牌撤销" value="REFRESH_TOKEN_REVOKED" />
          </el-select>
        </el-form-item>
        <el-form-item label="资源类型">
          <el-select v-model="filters.resource_type" placeholder="全部" clearable style="width: 120px">
            <el-option label="用户" value="user" />
            <el-option label="刷新令牌" value="refresh_token" />
          </el-select>
        </el-form-item>
        <el-form-item label="开始日期">
          <el-date-picker
            v-model="filters.date_from"
            type="date"
            placeholder="开始日期"
            clearable
            value-format="YYYY-MM-DD"
          />
        </el-form-item>
        <el-form-item label="结束日期">
          <el-date-picker
            v-model="filters.date_to"
            type="date"
            placeholder="结束日期"
            clearable
            value-format="YYYY-MM-DD"
          />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="fetchLogs">查询</el-button>
          <el-button @click="resetFilters">重置</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <!-- Log Table -->
    <el-card shadow="never" style="margin-top: 16px">
      <el-table :data="logs" v-loading="loading" stripe>
        <el-table-column label="时间" width="180">
          <template #default="{ row }">
            {{ row.created_at }}
          </template>
        </el-table-column>
        <el-table-column label="操作" width="160">
          <template #default="{ row }">
            <el-tag
              :type="row.action.includes('FAILED') || row.action.includes('REVOKED') || row.action.includes('REUSED') ? 'danger' : 'info'"
              size="small"
            >
              {{ actionLabel(row.action) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="摘要" min-width="200">
          <template #default="{ row }">
            {{ row.summary }}
          </template>
        </el-table-column>
        <el-table-column label="操作者" width="120">
          <template #default="{ row }">
            {{ row.actor_user_id || '-' }}
          </template>
        </el-table-column>
        <el-table-column label="资源" width="100">
          <template #default="{ row }">
            {{ row.resource_type || '-' }}
          </template>
        </el-table-column>
        <el-table-column label="IP" width="140">
          <template #default="{ row }">
            {{ row.ip_address || '-' }}
          </template>
        </el-table-column>
      </el-table>

      <div style="margin-top: 16px; text-align: right">
        <el-pagination
          v-model:current-page="pagination.page"
          v-model:page-size="pagination.page_size"
          :total="pagination.total"
          :page-sizes="[10, 20, 50]"
          layout="total, sizes, prev, pager, next"
          @change="fetchLogs"
        />
      </div>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref, onMounted } from 'vue'
import apiClient from '@/api/client'

// ============ Types ============

interface AuditLogItem {
  id: string
  actor_user_id: string | null
  action: string
  resource_type: string | null
  resource_id: string | null
  summary: string
  ip_address: string | null
  created_at: string
}

// ============ Action labels ============

const ACTION_LABELS: Record<string, string> = {
  LOGIN_SUCCESS: '登录成功',
  LOGIN_FAILED: '登录失败',
  LOGOUT: '退出登录',
  PASSWORD_CHANGED: '修改密码',
  USER_CREATED: '创建用户',
  USER_UPDATED: '更新用户',
  USER_ACTIVATED: '启用用户',
  USER_DEACTIVATED: '停用用户',
  USER_ROLE_CHANGED: '角色变更',
  USER_PASSWORD_RESET: '重置密码',
  REFRESH_TOKEN_REUSED: '令牌复用',
  REFRESH_TOKEN_REVOKED: '令牌撤销',
}

function actionLabel(action: string): string {
  return ACTION_LABELS[action] || action
}

// ============ State ============

const logs = ref<AuditLogItem[]>([])
const loading = ref(false)
const pagination = reactive({ page: 1, page_size: 20, total: 0, total_pages: 0 })
const filters = reactive({
  action: '',
  resource_type: '',
  date_from: '',
  date_to: '',
})

// ============ Fetch ============

async function fetchLogs() {
  loading.value = true
  try {
    const params: Record<string, unknown> = {
      page: pagination.page,
      page_size: pagination.page_size,
    }
    if (filters.action) params.action = filters.action
    if (filters.resource_type) params.resource_type = filters.resource_type
    if (filters.date_from) params.date_from = filters.date_from
    if (filters.date_to) params.date_to = filters.date_to

    const response = await apiClient.get('/api/v1/audit-logs', { params })
    logs.value = response.data.items
    pagination.total = response.data.total
    pagination.total_pages = response.data.total_pages
  } catch {
    // Error handled by interceptor
  } finally {
    loading.value = false
  }
}

function resetFilters() {
  filters.action = ''
  filters.resource_type = ''
  filters.date_from = ''
  filters.date_to = ''
  pagination.page = 1
  fetchLogs()
}

onMounted(() => {
  fetchLogs()
})
</script>

<style scoped>
.audit-logs h2 {
  margin-bottom: 16px;
}
</style>
