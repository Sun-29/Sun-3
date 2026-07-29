<template>
  <div class="customers-page">
    <!-- Header -->
    <div class="page-header">
      <h2>客户资料</h2>
      <el-button
        v-if="canCreate"
        type="primary"
        @click="openCreateDialog"
      >
        <el-icon><Plus /></el-icon>
        新建客户
      </el-button>
    </div>

    <!-- Filters -->
    <el-card class="filter-card" shadow="never">
      <el-form :inline="true" :model="filters" size="default">
        <el-form-item label="关键词">
          <el-input
            v-model="filters.keyword"
            placeholder="客户代码/名称"
            clearable
            @clear="search"
            @keyup.enter="search"
          />
        </el-form-item>
        <el-form-item label="国家地区">
          <el-input
            v-model="filters.country_region"
            placeholder="国家或地区"
            clearable
            @clear="search"
          />
        </el-form-item>
        <el-form-item label="启用状态">
          <el-select
            v-model="filters.is_active"
            placeholder="全部"
            clearable
            style="width: 120px"
            @change="search"
          >
            <el-option label="启用" :value="true" />
            <el-option label="停用" :value="false" />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="search">查询</el-button>
          <el-button @click="resetFilters">重置</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <!-- Table -->
    <el-card class="table-card" shadow="never">
      <el-table
        v-loading="loading"
        :data="tableData"
        stripe
        style="width: 100%"
      >
        <el-table-column prop="customer_code" label="客户代码" width="120" />
        <el-table-column prop="name" label="客户名称" min-width="180" />
        <el-table-column prop="short_name" label="简称" width="120" />
        <el-table-column prop="country_region" label="国家地区" width="120" />
        <el-table-column v-if="isSensitiveRole" prop="contact_name" label="联系人" width="120" />
        <el-table-column v-if="isSensitiveRole" prop="contact_email" label="邮箱" width="180" />
        <el-table-column prop="owner_display_name" label="负责人" width="100" />
        <el-table-column label="状态" width="80" align="center">
          <template #default="{ row }">
            <el-tag :type="row.is_active ? 'success' : 'danger'" size="small">
              {{ row.is_active ? '启用' : '停用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column v-if="canModify" label="操作" width="200" fixed="right">
          <template #default="{ row }">
            <el-button
              v-if="canModifyRow(row)"
              text
              type="primary"
              size="small"
              @click="openEditDialog(row)"
            >
              编辑
            </el-button>
            <el-button
              v-if="authStore.userRole === 'ADMIN' && row.is_active"
              text
              type="warning"
              size="small"
              @click="handleDeactivate(row)"
            >
              停用
            </el-button>
            <el-button
              v-else-if="authStore.userRole === 'ADMIN'"
              text
              type="success"
              size="small"
              @click="handleActivate(row)"
            >
              启用
            </el-button>
          </template>
        </el-table-column>
      </el-table>

      <!-- Pagination -->
      <div class="pagination-wrapper">
        <el-pagination
          v-model:current-page="pagination.page"
          v-model:page-size="pagination.page_size"
          :total="pagination.total"
          :page-sizes="[10, 20, 50]"
          layout="total, sizes, prev, pager, next"
          @size-change="search"
          @current-change="search"
        />
      </div>
    </el-card>

    <!-- Create/Edit Dialog -->
    <el-dialog
      v-model="dialogVisible"
      :title="isEditing ? '编辑客户' : '新建客户'"
      width="600px"
      :close-on-click-modal="false"
      @closed="resetForm"
    >
      <el-form
        ref="formRef"
        :model="form"
        :rules="formRules"
        label-width="100px"
        label-position="right"
      >
        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="客户代码" prop="customer_code">
              <el-input
                v-model="form.customer_code"
                placeholder="内部客户代码"
                :disabled="isEditing"
              />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="简称" prop="short_name">
              <el-input v-model="form.short_name" placeholder="客户简称" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="客户名称" prop="name">
          <el-input v-model="form.name" placeholder="客户正式名称" />
        </el-form-item>
        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="国家地区" prop="country_region">
              <el-input v-model="form.country_region" placeholder="国家或地区" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="负责人" prop="owner_user_id">
              <el-input v-model="form.owner_user_id" placeholder="负责人用户ID（可选）" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="联系人" prop="contact_name">
              <el-input v-model="form.contact_name" placeholder="主要联系人" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="邮箱" prop="contact_email">
              <el-input v-model="form.contact_email" placeholder="联系人邮箱" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="电话" prop="contact_phone">
          <el-input v-model="form.contact_phone" placeholder="联系人电话" />
        </el-form-item>
        <el-form-item label="沟通说明" prop="communication_notes">
          <el-input
            v-model="form.communication_notes"
            type="textarea"
            :rows="3"
            placeholder="沟通说明或备注"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="handleSubmit">
          {{ isEditing ? '保存修改' : '创建客户' }}
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox, type FormInstance, type FormRules } from 'element-plus'
import { Plus } from '@element-plus/icons-vue'
import apiClient from '@/api/client'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()

// ============ Permissions ============

const SENSITIVE_ROLES = ['ADMIN', 'MANAGEMENT', 'BUSINESS']
const CAN_CREATE_ROLES = ['ADMIN', 'BUSINESS']
const CAN_MODIFY_ROLES = ['ADMIN', 'BUSINESS']

const isSensitiveRole = computed(() => SENSITIVE_ROLES.includes(authStore.userRole))
const canCreate = computed(() => CAN_CREATE_ROLES.includes(authStore.userRole))
const canModify = computed(() => CAN_MODIFY_ROLES.includes(authStore.userRole))

function canModifyRow(row: CustomerItem): boolean {
  if (authStore.userRole === 'ADMIN') return true
  return (
    authStore.userRole === 'BUSINESS' &&
    !!authStore.currentUser?.id &&
    authStore.currentUser.id === row.owner_user_id
  )
}

// ============ State ============

const loading = ref(false)
const submitting = ref(false)
const tableData = ref<CustomerItem[]>([])
const dialogVisible = ref(false)
const isEditing = ref(false)
const editingId = ref<string | null>(null)
const formRef = ref<FormInstance>()

interface CustomerItem {
  id: string
  customer_code: string
  name: string
  short_name: string | null
  country_region: string | null
  contact_name?: string | null
  contact_email?: string | null
  contact_phone?: string | null
  communication_notes?: string | null
  owner_user_id: string | null
  owner_display_name: string | null
  is_active: boolean
  created_at: string | null
  updated_at: string | null
}

const filters = reactive({
  keyword: '',
  country_region: '',
  is_active: undefined as boolean | undefined,
})

const pagination = reactive({
  page: 1,
  page_size: 20,
  total: 0,
  total_pages: 0,
})

const form = reactive({
  customer_code: '',
  name: '',
  short_name: '',
  country_region: '',
  contact_name: '',
  contact_email: '',
  contact_phone: '',
  communication_notes: '',
  owner_user_id: '',
})

const formRules: FormRules = {
  customer_code: [
    { required: true, message: '请输入客户代码', trigger: 'blur' },
    { max: 64, message: '客户代码不能超过64个字符', trigger: 'blur' },
  ],
  name: [
    { required: true, message: '请输入客户名称', trigger: 'blur' },
    { max: 200, message: '客户名称不能超过200个字符', trigger: 'blur' },
  ],
}

// ============ Methods ============

async function search() {
  loading.value = true
  try {
    const params: Record<string, unknown> = {
      page: pagination.page,
      page_size: pagination.page_size,
    }
    if (filters.keyword) params.keyword = filters.keyword
    if (filters.country_region) params.country_region = filters.country_region
    if (filters.is_active !== undefined) params.is_active = filters.is_active

    const response = await apiClient.get('/api/v1/customers', { params })
    const data = response.data
    tableData.value = data.items
    pagination.total = data.total
    pagination.total_pages = data.total_pages
  } finally {
    loading.value = false
  }
}

function resetFilters() {
  filters.keyword = ''
  filters.country_region = ''
  filters.is_active = undefined
  pagination.page = 1
  search()
}

function openCreateDialog() {
  isEditing.value = false
  editingId.value = null
  resetForm()
  dialogVisible.value = true
}

function openEditDialog(row: CustomerItem) {
  isEditing.value = true
  editingId.value = row.id
  form.customer_code = row.customer_code
  form.name = row.name
  form.short_name = row.short_name || ''
  form.country_region = row.country_region || ''
  form.contact_name = row.contact_name || ''
  form.contact_email = row.contact_email || ''
  form.contact_phone = row.contact_phone || ''
  form.communication_notes = row.communication_notes || ''
  form.owner_user_id = row.owner_user_id || ''
  dialogVisible.value = true
}

function resetForm() {
  form.customer_code = ''
  form.name = ''
  form.short_name = ''
  form.country_region = ''
  form.contact_name = ''
  form.contact_email = ''
  form.contact_phone = ''
  form.communication_notes = ''
  form.owner_user_id = ''
  formRef.value?.resetFields()
}

async function handleSubmit() {
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) return

  submitting.value = true
  try {
    const payload: Record<string, unknown> = {
      name: form.name,
      short_name: form.short_name || null,
      country_region: form.country_region || null,
      contact_name: form.contact_name || null,
      contact_email: form.contact_email || null,
      contact_phone: form.contact_phone || null,
      communication_notes: form.communication_notes || null,
      owner_user_id: form.owner_user_id || null,
    }

    if (isEditing.value && editingId.value) {
      await apiClient.patch(`/api/v1/customers/${editingId.value}`, payload)
      ElMessage.success('客户信息已更新')
    } else {
      ;(payload as Record<string, unknown>).customer_code = form.customer_code
      ;(payload as Record<string, unknown>).is_active = true
      await apiClient.post('/api/v1/customers', payload)
      ElMessage.success('客户创建成功')
    }

    dialogVisible.value = false
    search()
  } finally {
    submitting.value = false
  }
}

async function handleDeactivate(row: CustomerItem) {
  try {
    await ElMessageBox.confirm(
      `确定要停用客户"${row.name}"吗？停用后不影响历史开发款数据。`,
      '确认停用',
      { confirmButtonText: '确定停用', cancelButtonText: '取消', type: 'warning' }
    )
  } catch {
    return
  }

  try {
    await apiClient.post(`/api/v1/customers/${row.id}/deactivate`)
    ElMessage.success('客户已停用')
    search()
  } catch {
    // Error handled by interceptor
  }
}

async function handleActivate(row: CustomerItem) {
  try {
    await apiClient.post(`/api/v1/customers/${row.id}/activate`)
    ElMessage.success('客户已启用')
    search()
  } catch {
    // Error handled by interceptor
  }
}

// ============ Lifecycle ============

onMounted(() => {
  search()
})
</script>

<style scoped>
.customers-page {
  max-width: 1200px;
}

.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}

.page-header h2 {
  margin: 0;
  font-size: 20px;
  color: #303133;
}

.filter-card {
  margin-bottom: 16px;
}

.table-card {
  margin-bottom: 16px;
}

.pagination-wrapper {
  display: flex;
  justify-content: flex-end;
  margin-top: 16px;
}
</style>
