<template>
  <div class="development-page">
    <!-- Header -->
    <div class="page-header">
      <h2>开发款管理</h2>
      <el-button
        v-if="canCreate"
        type="primary"
        @click="openCreateDialog"
      >
        <el-icon><Plus /></el-icon>
        新建开发款
      </el-button>
    </div>

    <!-- Filters -->
    <el-card class="filter-card" shadow="never">
      <el-form :inline="true" :model="filters" size="default">
        <el-form-item label="关键词">
          <el-input
            v-model="filters.keyword"
            placeholder="款号/产品名称"
            clearable
            @clear="search"
            @keyup.enter="search"
          />
        </el-form-item>
        <el-form-item label="状态">
          <el-select
            v-model="filters.status"
            placeholder="全部"
            clearable
            style="width: 140px"
            @change="search"
          >
            <el-option
              v-for="s in STATUS_OPTIONS"
              :key="s.value"
              :label="s.label"
              :value="s.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="客户">
          <el-input
            v-model="filters.customer_id"
            placeholder="客户ID（可选）"
            clearable
            style="width: 260px"
          />
        </el-form-item>
        <el-form-item>
          <el-checkbox v-model="filters.blocked_only" @change="search">
            仅看阻塞
          </el-checkbox>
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
        <el-table-column label="优先款号" width="160">
          <template #default="{ row }">
            <span :style="{ fontWeight: row.customer_style_no ? 'bold' : 'normal' }">
              {{ row.display_style_no }}
            </span>
          </template>
        </el-table-column>
        <el-table-column prop="customer_name" label="客户" min-width="150" />
        <el-table-column prop="product_name" label="产品名称" min-width="130" />
        <el-table-column label="状态" width="120" align="center">
          <template #default="{ row }">
            <el-tag :type="statusTagType(row.status)" size="small">
              {{ row.status_label }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="阻塞" width="80" align="center">
          <template #default="{ row }">
            <el-tooltip
              v-if="row.is_blocked"
              :content="row.blocked_reason"
              placement="top"
            >
              <el-icon color="#e6a23c" :size="18"><WarningFilled /></el-icon>
            </el-tooltip>
            <span v-else>-</span>
          </template>
        </el-table-column>
        <el-table-column prop="target_date" label="目标日期" width="120">
          <template #default="{ row }">
            <span v-if="row.target_date" :class="{ 'target-soon': isTargetSoon(row.target_date) }">
              {{ formatDate(row.target_date) }}
            </span>
            <span v-else>-</span>
          </template>
        </el-table-column>
        <el-table-column prop="owner_display_name" label="负责人" width="100" />
        <el-table-column label="操作" width="260" fixed="right">
          <template #default="{ row }">
            <el-button text type="primary" size="small" @click="openDetailDialog(row)">
              详情
            </el-button>
            <el-button
              v-if="canModifyRow(row)"
              text
              type="primary"
              size="small"
              @click="openEditDialog(row)"
            >
              编辑
            </el-button>
            <el-dropdown
              v-if="canModifyRow(row) && row.status !== 'CANCELLED'"
              @command="(cmd: string) => handleStatusChange(row, cmd)"
            >
              <el-button text type="warning" size="small">
                状态<el-icon><ArrowDown /></el-icon>
              </el-button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item
                    v-for="t in getTransitions(row.status)"
                    :key="t.value"
                    :command="t.value"
                  >
                    {{ t.label }}
                  </el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
            <el-button
              v-if="authStore.userRole === 'ADMIN'"
              text
              type="danger"
              size="small"
              @click="handleDelete(row)"
            >
              删除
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
      :title="isEditing ? '编辑开发款' : '新建开发款'"
      width="700px"
      :close-on-click-modal="false"
      @closed="resetForm"
    >
      <el-form
        ref="formRef"
        :model="form"
        :rules="formRules"
        label-width="110px"
      >
        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="所属客户" prop="customer_id">
              <el-input
                v-model="form.customer_id"
                placeholder="客户UUID"
                :disabled="isEditing"
              />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="内部款号" prop="internal_style_no">
              <el-input
                v-model="form.internal_style_no"
                placeholder="自动转大写"
              />
            </el-form-item>
          </el-col>
        </el-row>
        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="客户款号" prop="customer_style_no">
              <el-input v-model="form.customer_style_no" placeholder="保留原始大小写" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="产品名称" prop="product_name">
              <el-input v-model="form.product_name" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="产品类别" prop="product_category">
              <el-input v-model="form.product_category" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="开发季" prop="season">
              <el-input v-model="form.season" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="颜色说明" prop="color_description">
              <el-input v-model="form.color_description" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="样品数量" prop="sample_quantity">
              <el-input-number v-model="form.sample_quantity" :min="1" :max="999" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="目标日期" prop="target_date">
              <el-date-picker
                v-model="form.target_date"
                type="date"
                placeholder="选择日期"
                style="width: 100%"
                value-format="YYYY-MM-DD"
              />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="收到资料时间" prop="source_received_at">
              <el-date-picker
                v-model="form.source_received_at"
                type="date"
                placeholder="选择日期"
                style="width: 100%"
                value-format="YYYY-MM-DD"
              />
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="负责人" prop="owner_user_id">
          <el-input v-model="form.owner_user_id" placeholder="负责人用户ID（可选）" />
        </el-form-item>
        <el-form-item label="客户要求摘要" prop="requirements_summary">
          <el-input
            v-model="form.requirements_summary"
            type="textarea"
            :rows="2"
          />
        </el-form-item>
        <el-form-item label="阻塞原因" prop="blocked_reason">
          <el-input
            v-model="form.blocked_reason"
            type="textarea"
            :rows="2"
            placeholder="暂停或阻塞原因（如适用）"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="handleSubmit">
          {{ isEditing ? '保存修改' : '创建开发款' }}
        </el-button>
      </template>
    </el-dialog>

    <!-- Detail Dialog -->
    <el-dialog
      v-model="detailVisible"
      title="开发款详情"
      width="750px"
    >
      <template v-if="detailItem">
        <el-descriptions :column="2" border>
          <el-descriptions-item label="优先款号">
            <strong>{{ detailItem.display_style_no }}</strong>
          </el-descriptions-item>
          <el-descriptions-item label="客户">
            {{ detailItem.customer_name }} ({{ detailItem.customer_code }})
          </el-descriptions-item>
          <el-descriptions-item label="内部款号">{{ detailItem.internal_style_no }}</el-descriptions-item>
          <el-descriptions-item label="客户款号">{{ detailItem.customer_style_no || '-' }}</el-descriptions-item>
          <el-descriptions-item label="产品名称">{{ detailItem.product_name || '-' }}</el-descriptions-item>
          <el-descriptions-item label="产品类别">{{ detailItem.product_category || '-' }}</el-descriptions-item>
          <el-descriptions-item label="开发季">{{ detailItem.season || '-' }}</el-descriptions-item>
          <el-descriptions-item label="颜色说明">{{ detailItem.color_description || '-' }}</el-descriptions-item>
          <el-descriptions-item label="样品数量">{{ detailItem.sample_quantity }}</el-descriptions-item>
          <el-descriptions-item label="状态">
            <el-tag :type="statusTagType(detailItem.status)" size="small">
              {{ detailItem.status_label }}
            </el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="目标日期">{{ formatDate(detailItem.target_date) }}</el-descriptions-item>
          <el-descriptions-item label="收到资料时间">{{ formatDate(detailItem.source_received_at) }}</el-descriptions-item>
          <el-descriptions-item label="负责人">{{ detailItem.owner_display_name || '-' }}</el-descriptions-item>
          <el-descriptions-item v-if="detailItem.blocked_reason" label="阻塞原因">
            <span style="color: #e6a23c">{{ detailItem.blocked_reason }}</span>
          </el-descriptions-item>
          <el-descriptions-item label="客户要求" :span="2">
            {{ detailItem.requirements_summary || '-' }}
          </el-descriptions-item>
        </el-descriptions>

        <!-- Sources -->
        <el-divider />
        <div class="sources-header">
          <h4>来源资料</h4>
          <el-button
            v-if="canCreate"
            text
            type="primary"
            size="small"
            @click="openAddSourceDialog"
          >
            <el-icon><Plus /></el-icon>
            添加
          </el-button>
        </div>
        <el-table v-if="sources.length > 0" :data="sources" size="small" style="margin-top: 8px">
          <el-table-column prop="source_type" label="类型" width="80" />
          <el-table-column prop="original_filename" label="文件名" min-width="150" />
          <el-table-column prop="external_reference" label="外部来源" min-width="150" />
          <el-table-column prop="notes" label="备注" min-width="120" />
          <el-table-column label="操作" width="80">
            <template #default="{ row: srcRow }">
              <el-button
                v-if="canCreate"
                text
                type="danger"
                size="small"
                @click="handleDeleteSource(srcRow)"
              >
                删除
              </el-button>
            </template>
          </el-table-column>
        </el-table>
        <el-empty v-else description="暂无来源资料" :image-size="60" />
      </template>
    </el-dialog>

    <!-- Add Source Dialog -->
    <el-dialog
      v-model="sourceDialogVisible"
      title="添加来源资料"
      width="500px"
      :close-on-click-modal="false"
      @closed="resetSourceForm"
    >
      <el-form ref="sourceFormRef" :model="sourceForm" label-width="90px">
        <el-form-item label="资料类型" prop="source_type" required>
          <el-select v-model="sourceForm.source_type" style="width: 100%">
            <el-option v-for="t in SOURCE_TYPES" :key="t.value" :label="t.label" :value="t.value" />
          </el-select>
        </el-form-item>
        <el-form-item label="原始文件名" prop="original_filename">
          <el-input v-model="sourceForm.original_filename" />
        </el-form-item>
        <el-form-item label="外部来源" prop="external_reference">
          <el-input v-model="sourceForm.external_reference" placeholder="邮件主题或来源说明" />
        </el-form-item>
        <el-form-item label="备注" prop="notes">
          <el-input v-model="sourceForm.notes" type="textarea" :rows="2" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="sourceDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="sourceSubmitting" @click="handleAddSource">
          添加
        </el-button>
      </template>
    </el-dialog>

    <!-- Status Change Dialog (for ON_HOLD reason) -->
    <el-dialog
      v-model="statusDialogVisible"
      title="变更状态"
      width="450px"
      :close-on-click-modal="false"
    >
      <el-form v-if="pendingStatusChange">
        <p style="margin-bottom: 12px">
          将状态变更为：<el-tag :type="statusTagType(pendingStatusChange.status)" size="small">
            {{ statusLabel(pendingStatusChange.status) }}
          </el-tag>
        </p>
        <el-form-item
          v-if="pendingStatusChange.status === 'ON_HOLD'"
          label="阻塞/暂停原因"
        >
          <el-input
            v-model="statusBlockedReason"
            type="textarea"
            :rows="2"
            placeholder="请输入阻塞或暂停原因"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="statusDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="statusSubmitting" @click="confirmStatusChange">
          确认变更
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox, type FormInstance, type FormRules } from 'element-plus'
import { Plus, ArrowDown, WarningFilled } from '@element-plus/icons-vue'
import apiClient from '@/api/client'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()

// ============ Constants ============

const STATUS_OPTIONS = [
  { value: 'DRAFT', label: '草稿' },
  { value: 'PENDING_CONFIRMATION', label: '等待确认' },
  { value: 'READY_FOR_INSTRUCTION', label: '可生成指令单' },
  { value: 'ON_HOLD', label: '暂停' },
  { value: 'CANCELLED', label: '已取消' },
]

const STATUS_LABEL_MAP: Record<string, string> = {}
STATUS_OPTIONS.forEach((s) => { STATUS_LABEL_MAP[s.value] = s.label })

const SOURCE_TYPES = [
  { value: 'EXCEL', label: 'Excel' },
  { value: 'PDF', label: 'PDF' },
  { value: 'IMAGE', label: '图片' },
  { value: 'EMAIL', label: '邮件' },
  { value: 'OTHER', label: '其他' },
]

// Valid transitions
const TRANSITIONS: Record<string, string[]> = {
  DRAFT: ['PENDING_CONFIRMATION', 'CANCELLED'],
  PENDING_CONFIRMATION: ['DRAFT', 'READY_FOR_INSTRUCTION', 'ON_HOLD'],
  READY_FOR_INSTRUCTION: ['ON_HOLD'],
  ON_HOLD: ['PENDING_CONFIRMATION', 'CANCELLED'],
  CANCELLED: [],
}

// ============ Permissions ============

const CAN_CREATE_ROLES = ['ADMIN', 'BUSINESS']

const canCreate = computed(() => CAN_CREATE_ROLES.includes(authStore.userRole))

function canModifyRow(row: DevItem): boolean {
  if (authStore.userRole === 'ADMIN') return true
  return (
    authStore.userRole === 'BUSINESS' &&
    !!authStore.currentUser?.id &&
    authStore.currentUser.id === row.owner_user_id
  )
}

// ============ Types ============

interface DevItem {
  id: string
  customer_id: string
  customer_name: string | null
  customer_code: string | null
  customer_style_no: string | null
  internal_style_no: string
  display_style_no: string
  product_name: string | null
  product_category: string | null
  season: string | null
  color_description: string | null
  sample_quantity: number
  requirements_summary: string | null
  source_received_at: string | null
  target_date: string | null
  owner_user_id: string | null
  owner_display_name: string | null
  status: string
  status_label: string
  blocked_reason: string | null
  is_blocked: boolean
  created_at: string | null
  updated_at: string | null
}

interface SourceItem {
  id: string
  development_item_id: string
  source_type: string
  original_filename: string | null
  storage_path: string | null
  external_reference: string | null
  mime_type: string | null
  file_size: number | null
  notes: string | null
  uploaded_by: string | null
  created_at: string | null
}

// ============ State ============

const loading = ref(false)
const submitting = ref(false)
const tableData = ref<DevItem[]>([])
const dialogVisible = ref(false)
const isEditing = ref(false)
const editingId = ref<string | null>(null)
const formRef = ref<FormInstance>()

// Detail
const detailVisible = ref(false)
const detailItem = ref<DevItem | null>(null)
const sources = ref<SourceItem[]>([])

// Source dialog
const sourceDialogVisible = ref(false)
const sourceSubmitting = ref(false)
const sourceFormRef = ref<FormInstance>()
const sourceForm = reactive({
  source_type: 'EXCEL',
  original_filename: '',
  external_reference: '',
  notes: '',
})

// Status change dialog
const statusDialogVisible = ref(false)
const statusSubmitting = ref(false)
const pendingStatusChange = ref<{ row: DevItem; status: string } | null>(null)
const statusBlockedReason = ref('')

const filters = reactive({
  keyword: '',
  status: '',
  customer_id: '',
  blocked_only: false,
})

const pagination = reactive({
  page: 1,
  page_size: 20,
  total: 0,
  total_pages: 0,
})

const form = reactive({
  customer_id: '',
  customer_style_no: '',
  internal_style_no: '',
  product_name: '',
  product_category: '',
  season: '',
  color_description: '',
  sample_quantity: 1,
  requirements_summary: '',
  source_received_at: '',
  target_date: '',
  owner_user_id: '',
  blocked_reason: '',
})

const formRules: FormRules = {
  customer_id: [
    { required: true, message: '请选择客户', trigger: 'blur' },
  ],
  internal_style_no: [
    { required: true, message: '请输入内部款号', trigger: 'blur' },
    { max: 128, message: '内部款号不能超过128个字符', trigger: 'blur' },
  ],
  sample_quantity: [
    { required: true, message: '请输入样品数量', trigger: 'blur' },
    { type: 'number', min: 1, message: '样品数量至少为1', trigger: 'blur' },
  ],
}

// ============ Helpers ============

function statusTagType(status: string): string {
  switch (status) {
    case 'DRAFT': return 'info'
    case 'PENDING_CONFIRMATION': return 'warning'
    case 'READY_FOR_INSTRUCTION': return 'success'
    case 'ON_HOLD': return 'danger'
    case 'CANCELLED': return ''
    default: return 'info'
  }
}

function statusLabel(status: string): string {
  return STATUS_LABEL_MAP[status] || status
}

function getTransitions(status: string): { value: string; label: string }[] {
  const targets = TRANSITIONS[status] || []
  return targets.map((t) => ({ value: t, label: STATUS_LABEL_MAP[t] }))
}

function formatDate(d: string | null): string {
  if (!d) return '-'
  return d.split('T')[0]
}

function isTargetSoon(d: string | null): boolean {
  if (!d) return false
  const target = new Date(d)
  const now = new Date()
  const diff = target.getTime() - now.getTime()
  return diff > 0 && diff < 7 * 24 * 3600 * 1000 // within 7 days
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
    if (filters.status) params.status = filters.status
    if (filters.customer_id) params.customer_id = filters.customer_id
    if (filters.blocked_only) params.blocked_only = true

    const response = await apiClient.get('/api/v1/development-items', { params })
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
  filters.status = ''
  filters.customer_id = ''
  filters.blocked_only = false
  pagination.page = 1
  search()
}

function openCreateDialog() {
  isEditing.value = false
  editingId.value = null
  resetForm()
  dialogVisible.value = true
}

function openEditDialog(row: DevItem) {
  isEditing.value = true
  editingId.value = row.id
  form.customer_id = row.customer_id
  form.customer_style_no = row.customer_style_no || ''
  form.internal_style_no = row.internal_style_no
  form.product_name = row.product_name || ''
  form.product_category = row.product_category || ''
  form.season = row.season || ''
  form.color_description = row.color_description || ''
  form.sample_quantity = row.sample_quantity
  form.requirements_summary = row.requirements_summary || ''
  form.source_received_at = formatDate(row.source_received_at) === '-' ? '' : formatDate(row.source_received_at)
  form.target_date = formatDate(row.target_date) === '-' ? '' : formatDate(row.target_date)
  form.owner_user_id = row.owner_user_id || ''
  form.blocked_reason = row.blocked_reason || ''
  dialogVisible.value = true
}

function resetForm() {
  form.customer_id = ''
  form.customer_style_no = ''
  form.internal_style_no = ''
  form.product_name = ''
  form.product_category = ''
  form.season = ''
  form.color_description = ''
  form.sample_quantity = 1
  form.requirements_summary = ''
  form.source_received_at = ''
  form.target_date = ''
  form.owner_user_id = ''
  form.blocked_reason = ''
  formRef.value?.resetFields()
}

async function handleSubmit() {
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) return

  submitting.value = true
  try {
    const payload: Record<string, unknown> = {
      customer_style_no: form.customer_style_no || null,
      internal_style_no: form.internal_style_no,
      product_name: form.product_name || null,
      product_category: form.product_category || null,
      season: form.season || null,
      color_description: form.color_description || null,
      sample_quantity: form.sample_quantity,
      requirements_summary: form.requirements_summary || null,
      source_received_at: form.source_received_at ? form.source_received_at + 'T00:00:00' : null,
      target_date: form.target_date ? form.target_date + 'T00:00:00' : null,
      owner_user_id: form.owner_user_id || null,
      blocked_reason: form.blocked_reason || null,
    }

    if (isEditing.value && editingId.value) {
      await apiClient.patch(`/api/v1/development-items/${editingId.value}`, payload)
      ElMessage.success('开发款已更新')
    } else {
      ;(payload as Record<string, unknown>).customer_id = form.customer_id
      await apiClient.post('/api/v1/development-items', payload)
      ElMessage.success('开发款创建成功')
    }

    dialogVisible.value = false
    search()
  } finally {
    submitting.value = false
  }
}

async function openDetailDialog(row: DevItem) {
  detailItem.value = row
  detailVisible.value = true
  // Load sources
  try {
    const response = await apiClient.get(`/api/v1/development-items/${row.id}/sources`)
    sources.value = response.data.items
  } catch {
    sources.value = []
  }
}

function handleStatusChange(row: DevItem, newStatus: string) {
  pendingStatusChange.value = { row, status: newStatus }
  statusBlockedReason.value = ''
  statusDialogVisible.value = true
}

async function confirmStatusChange() {
  if (!pendingStatusChange.value) return

  statusSubmitting.value = true
  try {
    const payload: Record<string, unknown> = { status: pendingStatusChange.value.status }
    if (pendingStatusChange.value.status === 'ON_HOLD') {
      payload.blocked_reason = statusBlockedReason.value || '未指定原因'
    }
    await apiClient.post(
      `/api/v1/development-items/${pendingStatusChange.value.row.id}/status`,
      payload
    )
    ElMessage.success('状态变更成功')
    statusDialogVisible.value = false
    pendingStatusChange.value = null
    search()
  } finally {
    statusSubmitting.value = false
  }
}

async function handleDelete(row: DevItem) {
  try {
    await ElMessageBox.confirm(
      `确定要删除开发款"${row.display_style_no}"吗？此操作为软删除。`,
      '确认删除',
      { confirmButtonText: '确定删除', cancelButtonText: '取消', type: 'warning' }
    )
  } catch {
    return
  }

  try {
    await apiClient.delete(`/api/v1/development-items/${row.id}`)
    ElMessage.success('开发款已删除')
    search()
  } catch {
    // Error handled by interceptor
  }
}

// Source management
function openAddSourceDialog() {
  resetSourceForm()
  sourceDialogVisible.value = true
}

function resetSourceForm() {
  sourceForm.source_type = 'EXCEL'
  sourceForm.original_filename = ''
  sourceForm.external_reference = ''
  sourceForm.notes = ''
}

async function handleAddSource() {
  if (!detailItem.value) return

  sourceSubmitting.value = true
  try {
    await apiClient.post(
      `/api/v1/development-items/${detailItem.value.id}/sources`,
      {
        source_type: sourceForm.source_type,
        original_filename: sourceForm.original_filename || null,
        external_reference: sourceForm.external_reference || null,
        notes: sourceForm.notes || null,
      }
    )
    ElMessage.success('来源资料已添加')
    sourceDialogVisible.value = false
    // Reload sources
    const resp = await apiClient.get(`/api/v1/development-items/${detailItem.value.id}/sources`)
    sources.value = resp.data.items
  } finally {
    sourceSubmitting.value = false
  }
}

async function handleDeleteSource(src: SourceItem) {
  if (!detailItem.value) return
  try {
    await ElMessageBox.confirm('确定要删除此来源资料吗？', '确认删除', {
      confirmButtonText: '删除',
      cancelButtonText: '取消',
      type: 'warning',
    })
  } catch {
    return
  }

  try {
    await apiClient.delete(
      `/api/v1/development-items/${detailItem.value.id}/sources/${src.id}`
    )
    ElMessage.success('来源资料已删除')
    const resp = await apiClient.get(`/api/v1/development-items/${detailItem.value.id}/sources`)
    sources.value = resp.data.items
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
.development-page {
  max-width: 1400px;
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

.target-soon {
  color: #e6a23c;
  font-weight: bold;
}

.sources-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.sources-header h4 {
  margin: 0;
}
</style>
