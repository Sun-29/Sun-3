<template>
  <div class="materials-page">
    <div class="page-header"><h2>材料管理</h2></div>
    <el-tabs v-model="activeTab">
      <!-- Suppliers Tab -->
      <el-tab-pane label="供应商" name="suppliers">
        <el-card shadow="never">
          <div style="margin-bottom:12px">
            <el-button v-if="canManage" type="primary" size="small" @click="openSupplierDialog()">新增供应商</el-button>
            <el-input v-model="supKeyword" placeholder="搜索" clearable style="width:200px;margin-left:8px" @keyup.enter="loadSuppliers" />
            <el-button size="small" @click="loadSuppliers">查询</el-button>
          </div>
          <el-table :data="suppliers" stripe size="small">
            <el-table-column prop="supplier_code" label="代码" width="100" />
            <el-table-column prop="name" label="名称" min-width="150" />
            <el-table-column prop="supplier_type" label="类型" width="100" />
            <el-table-column prop="is_active" label="状态" width="70"><template #default="{row}"><el-tag :type="row.is_active?'success':'danger'" size="small">{{row.is_active?'启用':'停用'}}</el-tag></template></el-table-column>
            <el-table-column v-if="isSensitive" prop="contact_name" label="联系人" width="100" />
            <el-table-column v-if="isSensitive" prop="contact_phone" label="电话" width="120" />
          </el-table>
        </el-card>
      </el-tab-pane>

      <!-- Materials Tab -->
      <el-tab-pane label="材料目录" name="materials">
        <el-card shadow="never">
          <div style="margin-bottom:12px">
            <el-button v-if="canManage" type="primary" size="small" @click="openMaterialDialog()">新增材料</el-button>
            <el-input v-model="matKeyword" placeholder="搜索" clearable style="width:200px;margin-left:8px" @keyup.enter="loadMaterials" />
            <el-button size="small" @click="loadMaterials">查询</el-button>
          </div>
          <el-table :data="materials" stripe size="small">
            <el-table-column prop="material_code" label="代码" width="100" />
            <el-table-column prop="name" label="名称" min-width="150" />
            <el-table-column prop="material_category" label="类别" width="80" />
            <el-table-column prop="default_unit" label="单位" width="60" />
            <el-table-column prop="specification" label="规格" width="120" />
          </el-table>
        </el-card>
      </el-tab-pane>

      <!-- Demands Tab -->
      <el-tab-pane label="材料需求" name="demands">
        <el-card shadow="never">
          <el-form :inline="true" size="small">
            <el-form-item label="指令单ID"><el-input v-model="demandSheetId" placeholder="UUID" style="width:300px" /></el-form-item>
            <el-form-item><el-button type="primary" @click="loadDemands">查询需求</el-button></el-form-item>
            <el-form-item><el-button v-if="canManage && demandSheetId" type="success" @click="generateDemands">生成需求批次</el-button></el-form-item>
          </el-form>
          <div v-if="demands.length">
            <h4>需求批次: {{ demandBatchId }} (状态: {{ demandBatchStatus }})</h4>
            <el-table :data="demands" stripe size="small">
              <el-table-column prop="material_name_snapshot" label="材料" min-width="130" />
              <el-table-column prop="color_snapshot" label="颜色" width="80" />
              <el-table-column prop="supplier_source_label" label="来源" width="100" />
              <el-table-column prop="required_quantity" label="需求量" width="80" />
              <el-table-column label="到货" width="70"><template #default="{row}">{{row.received_quantity}}</template></el-table-column>
              <el-table-column label="短缺" width="70"><template #default="{row}"><span :style="{color:row.shortage_quantity>0?'#f56c6c':'#67c23a'}">{{row.shortage_quantity}}</span></template></el-table-column>
              <el-table-column prop="status" label="状态" width="80"><template #default="{row}"><el-tag :type="row.status==='READY'?'success':row.status==='PARTIAL'?'warning':'info'" size="small">{{row.status}}</el-tag></template></el-table-column>
            </el-table>
          </div>
          <el-empty v-else description="输入指令单ID查询或生成材料需求" :image-size="40" />
        </el-card>
      </el-tab-pane>
    </el-tabs>

    <!-- Supplier Dialog -->
    <el-dialog v-model="supDialog" :title="editingSup?'编辑供应商':'新增供应商'" width="500px" @closed="resetSupForm">
      <el-form :model="supForm" label-width="80px" size="small">
        <el-form-item label="代码" required><el-input v-model="supForm.supplier_code" /></el-form-item>
        <el-form-item label="名称" required><el-input v-model="supForm.name" /></el-form-item>
        <el-form-item label="类型"><el-select v-model="supForm.supplier_type"><el-option v-for="t in ['MATERIAL','OUTSOLE','BOTH','OTHER']" :key="t" :label="t" :value="t" /></el-select></el-form-item>
        <el-form-item label="联系人"><el-input v-model="supForm.contact_name" /></el-form-item>
        <el-form-item label="电话"><el-input v-model="supForm.contact_phone" /></el-form-item>
        <el-form-item label="邮箱"><el-input v-model="supForm.contact_email" /></el-form-item>
        <el-form-item label="地址"><el-input v-model="supForm.address" /></el-form-item>
        <el-form-item label="备注"><el-input v-model="supForm.notes" type="textarea" :rows="2" /></el-form-item>
      </el-form>
      <template #footer><el-button @click="supDialog=false">取消</el-button><el-button type="primary" @click="saveSupplier">保存</el-button></template>
    </el-dialog>

    <!-- Material Dialog -->
    <el-dialog v-model="matDialog" title="新增材料" width="500px" @closed="resetMatForm">
      <el-form :model="matForm" label-width="80px" size="small">
        <el-form-item label="代码" required><el-input v-model="matForm.material_code" /></el-form-item>
        <el-form-item label="名称" required><el-input v-model="matForm.name" /></el-form-item>
        <el-form-item label="类别"><el-select v-model="matForm.material_category"><el-option v-for="c in CATS" :key="c" :label="c" :value="c" /></el-select></el-form-item>
        <el-form-item label="单位"><el-input v-model="matForm.default_unit" /></el-form-item>
        <el-form-item label="规格"><el-input v-model="matForm.specification" /></el-form-item>
        <el-form-item label="备注"><el-input v-model="matForm.notes" type="textarea" :rows="2" /></el-form-item>
      </el-form>
      <template #footer><el-button @click="matDialog=false">取消</el-button><el-button type="primary" @click="saveMaterial">保存</el-button></template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import apiClient from '@/api/client'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const canManage = computed(() => ['ADMIN','MATERIAL'].includes(auth.userRole))
const isSensitive = computed(() => ['ADMIN','MANAGEMENT','BUSINESS','MATERIAL'].includes(auth.userRole))
const activeTab = ref('suppliers')
const CATS = ['UPPER','LINING','INSOLE','OUTSOLE','HEEL','HARDWARE','ACCESSORY','PACKAGING','OTHER']

// Suppliers
const suppliers = ref<any[]>([])
const supKeyword = ref('')
const supDialog = ref(false); const editingSup = ref(false)
const supForm = ref({supplier_code:'',name:'',supplier_type:'MATERIAL',contact_name:'',contact_phone:'',contact_email:'',address:'',notes:''})
function resetSupForm() { supForm.value = {supplier_code:'',name:'',supplier_type:'MATERIAL',contact_name:'',contact_phone:'',contact_email:'',address:'',notes:''} }
function openSupplierDialog() { editingSup.value = false; resetSupForm(); supDialog.value = true }
async function loadSuppliers() {
  const r = await apiClient.get('/api/v1/suppliers', {params:{keyword:supKeyword.value||undefined}})
  suppliers.value = r.data.items
}
async function saveSupplier() {
  try { await apiClient.post('/api/v1/suppliers', supForm.value); ElMessage.success('已创建'); supDialog.value = false; loadSuppliers() } catch {}
}

// Materials
const materials = ref<any[]>([])
const matKeyword = ref('')
const matDialog = ref(false)
const matForm = ref({material_code:'',name:'',material_category:'OTHER',default_unit:'',specification:'',notes:''})
function resetMatForm() { matForm.value = {material_code:'',name:'',material_category:'OTHER',default_unit:'',specification:'',notes:''} }
function openMaterialDialog() { resetMatForm(); matDialog.value = true }
async function loadMaterials() {
  const r = await apiClient.get('/api/v1/materials', {params:{keyword:matKeyword.value||undefined}})
  materials.value = r.data.items
}
async function saveMaterial() {
  try { await apiClient.post('/api/v1/materials', matForm.value); ElMessage.success('已创建'); matDialog.value = false; loadMaterials() } catch {}
}

// Demands
const demandSheetId = ref('')
const demands = ref<any[]>([])
const demandBatchId = ref(''); const demandBatchStatus = ref('')
async function loadDemands() {
  if (!demandSheetId.value) return
  try { const r = await apiClient.get(`/api/v1/instruction-sheets/${demandSheetId.value}/material-demands`); demands.value = r.data.demands; demandBatchId.value = r.data.batch_id; demandBatchStatus.value = r.data.status } catch { demands.value = [] }
}
async function generateDemands() {
  if (!demandSheetId.value) return
  try { const r = await apiClient.post(`/api/v1/instruction-sheets/${demandSheetId.value}/material-demands/generate`); demands.value = r.data.demands; demandBatchId.value = r.data.batch_id; demandBatchStatus.value = r.data.status; ElMessage.success(`已生成${r.data.total}条材料需求`) } catch {}
}

onMounted(() => { loadSuppliers(); loadMaterials() })
</script>
<style scoped>
.materials-page { max-width: 1400px }
.page-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px }
.page-header h2 { margin: 0; font-size: 20px }
</style>
