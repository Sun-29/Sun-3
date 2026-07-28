<template>
  <div class="user-management">
    <h2>用户管理</h2>

    <!-- Filters -->
    <el-card class="filter-card" shadow="never">
      <el-form :inline="true" :model="filters">
        <el-form-item label="用户名">
          <el-input v-model="filters.username" placeholder="搜索用户名" clearable />
        </el-form-item>
        <el-form-item label="显示名称">
          <el-input v-model="filters.display_name" placeholder="搜索显示名称" clearable />
        </el-form-item>
        <el-form-item label="角色">
          <el-select v-model="filters.role" placeholder="全部" clearable style="width: 120px">
            <el-option label="系统管理员" value="ADMIN" />
            <el-option label="管理" value="MANAGEMENT" />
            <el-option label="业务" value="BUSINESS" />
            <el-option label="材料" value="MATERIAL" />
            <el-option label="裁断" value="CUTTING" />
            <el-option label="面部" value="UPPER" />
            <el-option label="底部" value="BOTTOM" />
          </el-select>
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="filters.is_active" placeholder="全部" clearable style="width: 100px">
            <el-option label="启用" :value="true" />
            <el-option label="停用" :value="false" />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="fetchUsers">查询</el-button>
          <el-button @click="resetFilters">重置</el-button>
          <el-button type="success" @click="showCreateDialog">创建用户</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <!-- User Table -->
    <el-card shadow="never" style="margin-top: 16px">
      <el-table :data="users" v-loading="tableLoading" stripe>
        <el-table-column prop="username" label="用户名" min-width="120" />
        <el-table-column prop="display_name" label="显示名称" min-width="120" />
        <el-table-column label="角色" width="120">
          <template #default="{ row }">
            <el-tag size="small">{{ row.role_label }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="80">
          <template #default="{ row }">
            <el-tag :type="row.is_active ? 'success' : 'danger'" size="small">
              {{ row.is_active ? '启用' : '停用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="最后登录" min-width="160">
          <template #default="{ row }">
            {{ row.last_login_at || '-' }}
          </template>
        </el-table-column>
        <el-table-column label="操作" width="280" fixed="right">
          <template #default="{ row }">
            <el-button text type="primary" size="small" @click="showEditDialog(row)">
              编辑
            </el-button>
            <el-button text type="warning" size="small" @click="showResetPassword(row)">
              重置密码
            </el-button>
            <el-button
              text
              :type="row.is_active ? 'danger' : 'success'"
              size="small"
              @click="toggleUserStatus(row)"
            >
              {{ row.is_active ? '停用' : '启用' }}
            </el-button>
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
          @change="fetchUsers"
        />
      </div>
    </el-card>

    <!-- Create/Edit Dialog -->
    <el-dialog
      v-model="dialogVisible"
      :title="editingUser ? '编辑用户' : '创建用户'"
      width="480px"
      :close-on-click-modal="false"
    >
      <el-form
        ref="userFormRef"
        :model="userForm"
        :rules="userFormRules"
        label-position="top"
      >
        <el-form-item label="用户名" prop="username" v-if="!editingUser">
          <el-input v-model="userForm.username" placeholder="3-64个字符" />
        </el-form-item>
        <el-form-item label="显示名称" prop="display_name">
          <el-input v-model="userForm.display_name" placeholder="显示名称" />
        </el-form-item>
        <el-form-item label="角色" prop="role">
          <el-select v-model="userForm.role" style="width: 100%">
            <el-option label="系统管理员" value="ADMIN" />
            <el-option label="管理" value="MANAGEMENT" />
            <el-option label="业务" value="BUSINESS" />
            <el-option label="材料" value="MATERIAL" />
            <el-option label="裁断" value="CUTTING" />
            <el-option label="面部" value="UPPER" />
            <el-option label="底部" value="BOTTOM" />
          </el-select>
        </el-form-item>
        <el-form-item label="初始密码" prop="initial_password" v-if="!editingUser">
          <el-input
            v-model="userForm.initial_password"
            type="password"
            show-password
            placeholder="至少8个字符"
          />
        </el-form-item>
        <el-form-item label="启用" prop="is_active" v-if="editingUser">
          <el-switch v-model="userForm.is_active" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="dialogLoading" @click="submitUserForm">
          {{ editingUser ? '保存' : '创建' }}
        </el-button>
      </template>
    </el-dialog>

    <!-- Reset Password Dialog -->
    <el-dialog
      v-model="resetPwdVisible"
      title="重置密码"
      width="400px"
      :close-on-click-modal="false"
    >
      <p>正在为用户 <strong>{{ resetTarget?.username }}</strong> 重置密码</p>
      <el-form
        ref="resetPwdFormRef"
        :model="resetPwdForm"
        :rules="resetPwdRules"
        label-position="top"
      >
        <el-form-item label="新密码" prop="new_password">
          <el-input
            v-model="resetPwdForm.new_password"
            type="password"
            show-password
            placeholder="至少8个字符"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="resetPwdVisible = false">取消</el-button>
        <el-button type="primary" :loading="resetPwdLoading" @click="submitResetPassword">
          确认重置
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref, computed, onMounted } from 'vue'
import apiClient from '@/api/client'
import { useAuthStore } from '@/stores/auth'
import { ElMessage, ElMessageBox, type FormInstance, type FormRules } from 'element-plus'

const authStore = useAuthStore()

// ============ Types ============

interface UserItem {
  id: string
  username: string
  display_name: string
  role: string
  role_label: string
  is_active: boolean
  last_login_at: string | null
  created_at: string | null
}

// ============ State ============

const users = ref<UserItem[]>([])
const tableLoading = ref(false)
const pagination = reactive({ page: 1, page_size: 20, total: 0, total_pages: 0 })
const filters = reactive({
  username: '',
  display_name: '',
  role: '' as string,
  is_active: null as boolean | null,
})

// ============ Fetch users ============

async function fetchUsers() {
  tableLoading.value = true
  try {
    const params: Record<string, unknown> = {
      page: pagination.page,
      page_size: pagination.page_size,
    }
    if (filters.username) params.username = filters.username
    if (filters.display_name) params.display_name = filters.display_name
    if (filters.role) params.role = filters.role
    if (filters.is_active !== null && filters.is_active !== undefined)
      params.is_active = filters.is_active

    const response = await apiClient.get('/api/v1/users', { params })
    users.value = response.data.items
    pagination.total = response.data.total
    pagination.total_pages = response.data.total_pages
  } catch {
    // Error handled by interceptor
  } finally {
    tableLoading.value = false
  }
}

function resetFilters() {
  filters.username = ''
  filters.display_name = ''
  filters.role = ''
  filters.is_active = null
  pagination.page = 1
  fetchUsers()
}

// ============ Create/Edit Dialog ============

const dialogVisible = ref(false)
const dialogLoading = ref(false)
const editingUser = ref<UserItem | null>(null)
const userFormRef = ref<FormInstance>()
const userForm = reactive({
  username: '',
  display_name: '',
  role: 'BUSINESS' as string,
  initial_password: '',
  is_active: true,
})

const userFormRules: FormRules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  display_name: [{ required: true, message: '请输入显示名称', trigger: 'blur' }],
  role: [{ required: true, message: '请选择角色', trigger: 'change' }],
  initial_password: [
    { required: true, message: '请输入密码', trigger: 'blur' },
    { min: 8, message: '密码至少需要8个字符', trigger: 'blur' },
  ],
}

function showCreateDialog() {
  editingUser.value = null
  userForm.username = ''
  userForm.display_name = ''
  userForm.role = 'BUSINESS'
  userForm.initial_password = ''
  userForm.is_active = true
  dialogVisible.value = true
}

function showEditDialog(user: UserItem) {
  editingUser.value = user
  userForm.display_name = user.display_name
  userForm.role = user.role
  userForm.is_active = user.is_active
  dialogVisible.value = true
}

async function submitUserForm() {
  const valid = await userFormRef.value?.validate().catch(() => false)
  if (!valid) return

  dialogLoading.value = true
  try {
    if (editingUser.value) {
      await apiClient.patch(`/api/v1/users/${editingUser.value.id}`, {
        display_name: userForm.display_name,
        role: userForm.role,
        is_active: userForm.is_active,
      })
      ElMessage.success('用户更新成功')
    } else {
      await apiClient.post('/api/v1/users', {
        username: userForm.username,
        display_name: userForm.display_name,
        role: userForm.role,
        initial_password: userForm.initial_password,
        is_active: true,
      })
      ElMessage.success('用户创建成功')
    }
    dialogVisible.value = false
    fetchUsers()
  } catch {
    // Error handled by interceptor
  } finally {
    dialogLoading.value = false
  }
}

// ============ Toggle Status ============

async function toggleUserStatus(user: UserItem) {
  const action = user.is_active ? '停用' : '启用'
  try {
    await ElMessageBox.confirm(
      `确认${action}用户 "${user.username}" 吗？`,
      `${action}用户`,
      { confirmButtonText: '确认', cancelButtonText: '取消', type: 'warning' }
    )
  } catch {
    return
  }

  try {
    await apiClient.patch(`/api/v1/users/${user.id}`, {
      is_active: !user.is_active,
    })
    ElMessage.success(`用户已${action}`)
    fetchUsers()
  } catch {
    // Error handled by interceptor
  }
}

// ============ Reset Password ============

const resetPwdVisible = ref(false)
const resetPwdLoading = ref(false)
const resetTarget = ref<UserItem | null>(null)
const resetPwdFormRef = ref<FormInstance>()
const resetPwdForm = reactive({ new_password: '' })

const resetPwdRules: FormRules = {
  new_password: [
    { required: true, message: '请输入新密码', trigger: 'blur' },
    { min: 8, message: '密码至少需要8个字符', trigger: 'blur' },
  ],
}

function showResetPassword(user: UserItem) {
  resetTarget.value = user
  resetPwdForm.new_password = ''
  resetPwdVisible.value = true
}

async function submitResetPassword() {
  const valid = await resetPwdFormRef.value?.validate().catch(() => false)
  if (!valid) return

  resetPwdLoading.value = true
  try {
    await apiClient.post(`/api/v1/users/${resetTarget.value!.id}/reset-password`, {
      new_password: resetPwdForm.new_password,
    })
    ElMessage.success('密码重置成功')
    resetPwdVisible.value = false
  } catch {
    // Error handled by interceptor
  } finally {
    resetPwdLoading.value = false
  }
}

// ============ Init ============

onMounted(() => {
  fetchUsers()
})
</script>

<style scoped>
.user-management h2 {
  margin-bottom: 16px;
}

.filter-card :deep(.el-form-item) {
  margin-bottom: 0;
}
</style>
