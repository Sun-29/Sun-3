<template>
  <div class="instruction-page">
    <div class="page-header">
      <h2>内部指令单</h2>
    </div>

    <!-- Filters -->
    <el-card class="filter-card" shadow="never">
      <el-form :inline="true" :model="filters" size="default">
        <el-form-item label="关键词">
          <el-input v-model="filters.keyword" placeholder="指令单编号" clearable @clear="search" @keyup.enter="search" style="width: 200px" />
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="filters.status" placeholder="全部" clearable style="width: 130px" @change="search">
            <el-option v-for="s in STATUS_OPTIONS" :key="s.value" :label="s.label" :value="s.value" />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-checkbox v-model="filters.confirmed_only" @change="search">仅已确认</el-checkbox>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="search">查询</el-button>
          <el-button @click="resetFilters">重置</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <!-- Table -->
    <el-card class="table-card" shadow="never">
      <el-table v-loading="loading" :data="tableData" stripe>
        <el-table-column prop="instruction_no" label="指令单编号" width="200" />
        <el-table-column label="款号" width="140">
          <template #default="{ row }"><strong>{{ row.display_style_no }}</strong></template>
        </el-table-column>
        <el-table-column prop="customer_name" label="客户" min-width="150" />
        <el-table-column label="状态" width="100" align="center">
          <template #default="{ row }">
            <el-tag :type="statusTagType(row.status)" size="small">{{ row.status_label }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="版本" width="120" align="center">
          <template #default="{ row }">
            v{{ row.current_version_number || '-' }}
            <span v-if="row.confirmed_version_number" style="color:#67c23a"> ✓v{{ row.confirmed_version_number }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="total_quantity" label="数量" width="80" align="center" />
        <el-table-column prop="owner_display_name" label="负责人" width="100" />
        <el-table-column label="操作" width="220" fixed="right">
          <template #default="{ row }">
            <el-button text type="primary" size="small" @click="openDetail(row)">详情</el-button>
            <el-button v-if="canSubmit(row)" text type="warning" size="small" @click="handleSubmit(row)">提交</el-button>
            <el-button v-if="canConfirm(row)" text type="success" size="small" @click="handleConfirm(row)">确认</el-button>
            <el-button v-if="canReject(row)" text type="danger" size="small" @click="handleReject(row)">驳回</el-button>
            <el-button v-if="canRevise(row)" text type="primary" size="small" @click="handleStartRevision(row)">修订</el-button>
            <el-button v-if="canCancel(row)" text type="danger" size="small" @click="handleCancel(row)">取消</el-button>
          </template>
        </el-table-column>
      </el-table>
      <div class="pagination-wrapper">
        <el-pagination v-model:current-page="pagination.page" v-model:page-size="pagination.page_size" :total="pagination.total" :page-sizes="[10, 20, 50]" layout="total, sizes, prev, pager, next" @size-change="search" @current-change="search" />
      </div>
    </el-card>

    <!-- Detail Dialog -->
    <el-dialog v-model="detailVisible" title="指令单详情" width="800px" @closed="detailItem = null">
      <template v-if="detailItem">
        <el-descriptions :column="2" border size="small">
          <el-descriptions-item label="指令单编号">{{ detailItem.instruction_no }}</el-descriptions-item>
          <el-descriptions-item label="状态"><el-tag :type="statusTagType(detailItem.status)" size="small">{{ detailItem.status_label }}</el-tag></el-descriptions-item>
          <el-descriptions-item label="优先款号">{{ detailItem.display_style_no }}</el-descriptions-item>
          <el-descriptions-item label="客户">{{ detailItem.customer_name }}</el-descriptions-item>
          <el-descriptions-item label="当前版本">v{{ detailItem.current_version_number || '-' }}</el-descriptions-item>
          <el-descriptions-item label="已确认版本">v{{ detailItem.confirmed_version_number || '-' }}</el-descriptions-item>
          <el-descriptions-item label="负责人">{{ detailItem.owner_display_name || '-' }}</el-descriptions-item>
          <el-descriptions-item label="总数量">{{ detailItem.total_quantity || '-' }}</el-descriptions-item>
        </el-descriptions>

        <!-- Tabs: Current Version / History / Reviews -->
        <el-tabs v-model="detailTab" style="margin-top: 16px">
          <el-tab-pane label="当前版本" name="version">
            <div v-if="currentVersion" class="version-content">
              <el-alert v-if="currentVersion.version_origin === 'AI_DRAFT'" title="AI 草稿，等待人工确认" type="warning" :closable="false" show-icon style="margin-bottom:12px" />
              <el-alert v-if="detailItem.status === 'CONFIRMED'" title="此版本已确认，不可编辑" type="success" :closable="false" show-icon style="margin-bottom:12px" />
              <el-descriptions :column="2" border size="small">
                <el-descriptions-item label="版本号">v{{ currentVersion.version_number }}</el-descriptions-item>
                <el-descriptions-item label="来源">{{ currentVersion.version_origin }}</el-descriptions-item>
                <el-descriptions-item label="客户代码">{{ currentVersion.customer_code_snapshot }}</el-descriptions-item>
                <el-descriptions-item label="客户名称">{{ currentVersion.customer_name_snapshot }}</el-descriptions-item>
                <el-descriptions-item label="客户款号">{{ currentVersion.customer_style_no_snapshot || '-' }}</el-descriptions-item>
                <el-descriptions-item label="内部款号">{{ currentVersion.internal_style_no_snapshot }}</el-descriptions-item>
                <el-descriptions-item label="产品名称">{{ currentVersion.product_name || '-' }}</el-descriptions-item>
                <el-descriptions-item label="产品类别">{{ currentVersion.product_category || '-' }}</el-descriptions-item>
                <el-descriptions-item label="开发季">{{ currentVersion.season || '-' }}</el-descriptions-item>
                <el-descriptions-item label="颜色说明">{{ currentVersion.color_description || '-' }}</el-descriptions-item>
                <el-descriptions-item label="总数量">{{ currentVersion.total_quantity }}</el-descriptions-item>
                <el-descriptions-item label="尺码体系">{{ currentVersion.size_system || '-' }}</el-descriptions-item>
                <el-descriptions-item label="大底来源">{{ currentVersion.outsole_source_label || '-' }}</el-descriptions-item>
                <el-descriptions-item label="大底供应商">{{ currentVersion.outsole_supplier_name || '-' }}</el-descriptions-item>
              </el-descriptions>

              <!-- Sizes -->
              <h4 style="margin-top:12px">尺码分配 <span style="color:#909399;font-size:13px">合计: {{ currentVersion.total_size_quantity }} / {{ currentVersion.total_quantity }}</span></h4>
              <el-table :data="currentVersion.sizes" size="small" border>
                <el-table-column prop="size_label" label="尺码" width="100" />
                <el-table-column prop="quantity" label="数量" width="100" />
              </el-table>

              <!-- Materials -->
              <h4 style="margin-top:12px">材料要求</h4>
              <el-table :data="currentVersion.materials" size="small" border v-if="currentVersion.materials.length">
                <el-table-column prop="material_category_label" label="类别" width="80" />
                <el-table-column prop="material_name" label="材料名称" min-width="130" />
                <el-table-column prop="color" label="颜色" width="80" />
                <el-table-column prop="specification" label="规格" width="100" />
                <el-table-column prop="supplier_source_label" label="供应来源" width="110" />
                <el-table-column prop="supplier_name" label="供应商" width="110" />
                <el-table-column prop="estimated_usage" label="单耗" width="70" />
                <el-table-column prop="required_quantity" label="需求数量" width="90" />
              </el-table>
              <el-empty v-else description="暂无材料要求" :image-size="40" />
            </div>
          </el-tab-pane>

          <el-tab-pane label="版本历史" name="history">
            <el-table :data="versions" size="small">
              <el-table-column prop="version_number" label="版本" width="70">
                <template #default="{ row }">v{{ row.version_number }}</template>
              </el-table-column>
              <el-table-column prop="version_origin" label="来源" width="110" />
              <el-table-column prop="total_quantity" label="数量" width="70" />
              <el-table-column prop="created_at" label="创建时间" min-width="150">
                <template #default="{ row }">{{ formatDate(row.created_at) }}</template>
              </el-table-column>
              <el-table-column label="操作" width="80">
                <template #default="{ row }">
                  <el-button text type="primary" size="small" @click="viewVersion(row)">查看</el-button>
                </template>
              </el-table-column>
            </el-table>
            <div v-if="versions.length >= 2" style="margin-top: 8px">
              <el-button size="small" @click="openCompare">对比版本</el-button>
            </div>
          </el-tab-pane>

          <el-tab-pane label="审核记录" name="reviews">
            <el-timeline v-if="reviews.length">
              <el-timeline-item v-for="r in reviews" :key="r.id" :timestamp="formatDate(r.created_at)" placement="top">
                <strong>{{ r.action_label }}</strong>
                <span v-if="r.actor_display_name"> — {{ r.actor_display_name }}</span>
                <div v-if="r.comment" style="color:#909399">{{ r.comment }}</div>
              </el-timeline-item>
            </el-timeline>
            <el-empty v-else description="暂无审核记录" :image-size="40" />
          </el-tab-pane>
        </el-tabs>
      </template>
    </el-dialog>

    <!-- Compare Dialog -->
    <el-dialog v-model="compareVisible" title="版本对比" width="800px">
      <el-form :inline="true">
        <el-form-item label="版本A"><el-select v-model="compareFrom" placeholder="选择版本" style="width:200px"><el-option v-for="v in versions" :key="v.id" :label="'v' + v.version_number" :value="v.id" /></el-select></el-form-item>
        <el-form-item label="版本B"><el-select v-model="compareTo" placeholder="选择版本" style="width:200px"><el-option v-for="v in versions" :key="v.id" :label="'v' + v.version_number" :value="v.id" /></el-select></el-form-item>
        <el-form-item><el-button type="primary" @click="doCompare">对比</el-button></el-form-item>
      </el-form>
      <div v-if="compareResult">
        <h4>变更字段</h4>
        <el-table :data="compareResult.changed_fields" size="small" border>
          <el-table-column prop="label" label="字段" width="150" />
          <el-table-column prop="old_value" label="旧值" />
          <el-table-column prop="new_value" label="新值" />
        </el-table>
        <div v-if="compareResult.sizes_changed.length || compareResult.sizes_added.length || compareResult.sizes_removed.length" style="margin-top:12px">
          <h4>尺码变化</h4>
          <p v-if="compareResult.sizes_added.length">新增: <span v-for="s in compareResult.sizes_added" :key="s.size_label">{{ s.size_label }}({{ s.quantity }}) </span></p>
          <p v-if="compareResult.sizes_removed.length">删除: <span v-for="s in compareResult.sizes_removed" :key="s.size_label">{{ s.size_label }} </span></p>
          <p v-if="compareResult.sizes_changed.length">变化: <span v-for="s in compareResult.sizes_changed" :key="s.size_label">{{ s.size_label }}: {{ s.old_quantity }}→{{ s.new_quantity }} </span></p>
        </div>
      </div>
    </el-dialog>

    <!-- Reject Dialog -->
    <el-dialog v-model="rejectVisible" title="驳回指令单" width="450px">
      <el-input v-model="rejectComment" type="textarea" :rows="3" placeholder="请输入驳回意见" />
      <template #footer>
        <el-button @click="rejectVisible = false">取消</el-button>
        <el-button type="danger" :loading="rejectSubmitting" @click="doReject">确认驳回</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import apiClient from '@/api/client'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()

const STATUS_OPTIONS = [
  { value: 'DRAFT', label: '草稿' }, { value: 'IN_REVIEW', label: '等待确认' },
  { value: 'CONFIRMED', label: '已确认' }, { value: 'REVISING', label: '修改中' },
  { value: 'REJECTED', label: '已驳回' }, { value: 'CANCELLED', label: '已取消' },
]

function statusTagType(s: string): string {
  const map: Record<string, string> = { DRAFT: 'info', IN_REVIEW: 'warning', CONFIRMED: 'success', REVISING: '', REJECTED: 'danger', CANCELLED: '' }
  return map[s] || 'info'
}

// === Permissions ===
function canSubmit(r: any) { return (authStore.userRole === 'ADMIN' || (authStore.userRole === 'BUSINESS' && isOwner(r))) && ['DRAFT','REJECTED','REVISING'].includes(r.status) }
function canConfirm(r: any) { return ['ADMIN','MANAGEMENT'].includes(authStore.userRole) && r.status === 'IN_REVIEW' }
function canReject(r: any) { return ['ADMIN','MANAGEMENT'].includes(authStore.userRole) && r.status === 'IN_REVIEW' }
function canRevise(r: any) { return (authStore.userRole === 'ADMIN' || (authStore.userRole === 'BUSINESS' && isOwner(r))) && r.status === 'CONFIRMED' }
function canCancel(r: any) { return (authStore.userRole === 'ADMIN' || (authStore.userRole === 'BUSINESS' && isOwner(r))) && ['DRAFT','REJECTED','REVISING'].includes(r.status) }
function isOwner(r: any): boolean {
  try { const u = JSON.parse(localStorage.getItem('shoeodm_current_user') || '{}'); return u.id === r.owner_user_id } catch { return false }
}

// === State ===
const loading = ref(false)
const tableData = ref<any[]>([])
const filters = reactive({ keyword: '', status: '', confirmed_only: false })
const pagination = reactive({ page: 1, page_size: 20, total: 0, total_pages: 0 })

const detailVisible = ref(false)
const detailItem = ref<any>(null)
const detailTab = ref('version')
const currentVersion = ref<any>(null)
const versions = ref<any[]>([])
const reviews = ref<any[]>([])

const compareVisible = ref(false)
const compareFrom = ref('')
const compareTo = ref('')
const compareResult = ref<any>(null)

const rejectVisible = ref(false)
const rejectComment = ref('')
const rejectSubmitting = ref(false)
const rejectSheetId = ref('')

// === Methods ===
async function search() {
  loading.value = true
  try {
    const params: any = { page: pagination.page, page_size: pagination.page_size }
    if (filters.keyword) params.keyword = filters.keyword
    if (filters.status) params.status = filters.status
    if (filters.confirmed_only) params.confirmed_only = true
    const r = await apiClient.get('/api/v1/instruction-sheets', { params })
    tableData.value = r.data.items; pagination.total = r.data.total; pagination.total_pages = r.data.total_pages
  } finally { loading.value = false }
}
function resetFilters() { filters.keyword = ''; filters.status = ''; filters.confirmed_only = false; pagination.page = 1; search() }

async function openDetail(row: any) {
  detailItem.value = row; detailVisible.value = true; detailTab.value = 'version'
  await Promise.all([loadCurrentVersion(row.id), loadVersions(row.id), loadReviews(row.id)])
}
async function loadCurrentVersion(id: string) {
  try { const r = await apiClient.get(`/api/v1/instruction-sheets/${id}/versions`); currentVersion.value = r.data.items[0] || null } catch { currentVersion.value = null }
}
async function loadVersions(id: string) {
  try { const r = await apiClient.get(`/api/v1/instruction-sheets/${id}/versions`); versions.value = r.data.items } catch { versions.value = [] }
}
async function loadReviews(id: string) {
  try { const r = await apiClient.get(`/api/v1/instruction-sheets/${id}/reviews`); reviews.value = r.data.items } catch { reviews.value = [] }
}
async function viewVersion(v: any) {
  if (!detailItem.value) return
  try { const r = await apiClient.get(`/api/v1/instruction-sheets/${detailItem.value.id}/versions/${v.id}`); currentVersion.value = r.data; detailTab.value = 'version' } catch {}
}

function openCompare() { compareVisible.value = true; compareFrom.value = ''; compareTo.value = ''; compareResult.value = null }
async function doCompare() {
  if (!compareFrom.value || !compareTo.value || !detailItem.value) return
  try { const r = await apiClient.get(`/api/v1/instruction-sheets/${detailItem.value.id}/compare`, { params: { from_version_id: compareFrom.value, to_version_id: compareTo.value } }); compareResult.value = r.data } catch {}
}

async function handleSubmit(r: any) { try { await apiClient.post(`/api/v1/instruction-sheets/${r.id}/submit`); ElMessage.success('已提交审核'); search() } catch {} }
async function handleConfirm(r: any) { try { await apiClient.post(`/api/v1/instruction-sheets/${r.id}/confirm`); ElMessage.success('已确认'); search() } catch {} }
function handleReject(r: any) { rejectSheetId.value = r.id; rejectComment.value = ''; rejectVisible.value = true }
async function doReject() { if (!rejectComment.value.trim()) { ElMessage.warning('请填写驳回意见'); return }; rejectSubmitting.value = true; try { await apiClient.post(`/api/v1/instruction-sheets/${rejectSheetId.value}/reject`, { comment: rejectComment.value }); ElMessage.success('已驳回'); rejectVisible.value = false; search() } finally { rejectSubmitting.value = false } }
async function handleStartRevision(r: any) { try { await apiClient.post(`/api/v1/instruction-sheets/${r.id}/start-revision`); ElMessage.success('已创建修订版本'); search() } catch {} }
async function handleCancel(r: any) { try { await ElMessageBox.confirm(`确定取消指令单 ${r.instruction_no} 吗？`, '确认取消', { type: 'warning' }) } catch { return }; try { await apiClient.post(`/api/v1/instruction-sheets/${r.id}/cancel`); ElMessage.success('已取消'); search() } catch {} }

function formatDate(d: string | null): string { if (!d) return '-'; return d.split('T')[0] + ' ' + (d.split('T')[1]?.split('.')[0] || '') }

onMounted(() => search())
</script>

<style scoped>
.instruction-page { max-width: 1400px }
.page-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px }
.page-header h2 { margin: 0; font-size: 20px; color: #303133 }
.filter-card, .table-card { margin-bottom: 16px }
.pagination-wrapper { display: flex; justify-content: flex-end; margin-top: 16px }
.version-content h4 { font-size: 14px; color: #303133 }
</style>
