<template>
  <div class="tasks-page">
    <div class="page-header"><h2>部门任务</h2></div>
    <el-tabs v-model="activeTab">
      <el-tab-pane label="任务看板" name="board">
        <el-card shadow="never">
          <el-form :inline="true" size="small">
            <el-form-item label="指令单ID"><el-input v-model="taskSheetId" placeholder="UUID" style="width:300px" /></el-form-item>
            <el-form-item><el-button type="primary" @click="loadTasks">查询任务</el-button></el-form-item>
            <el-form-item><el-button v-if="canGenerate && taskSheetId" type="success" @click="generateTasks">生成任务</el-button></el-form-item>
          </el-form>
          <div v-if="tasks.length" style="margin-top:12px">
            <el-alert v-if="groupRevisionWarning" title="存在新确认版本" type="warning" :closable="false" show-icon style="margin-bottom:12px" />
            <el-row :gutter="16">
              <el-col :span="8" v-for="t in tasks" :key="t.id">
                <el-card shadow="hover">
                  <template #header><div class="task-header"><span>{{ t.department_label }}</span><el-tag :type="statusColor(t.status)" size="small">{{ t.status_label }}</el-tag></div></template>
                  <div class="task-body">
                    <p>计划: {{ t.planned_quantity }} | 完成: {{ t.completed_quantity }}</p>
                    <p>材料: {{ t.material_readiness_status }}</p>
                    <p v-if="t.pause_reason" style="color:#f56c6c">暂停: {{ t.pause_reason }}</p>
                  </div>
                  <div class="task-actions" v-if="canOperate(t)">
                    <el-button v-if="t.status==='READY'" type="primary" size="small" @click="changeStatus(t.id,'IN_PROGRESS')">开始</el-button>
                    <el-button v-if="t.status==='IN_PROGRESS'" type="warning" size="small" @click="openPause(t)">暂停</el-button>
                    <el-button v-if="t.status==='IN_PROGRESS'" type="success" size="small" @click="changeStatus(t.id,'COMPLETED')">完成</el-button>
                    <el-button v-if="t.status==='PAUSED'" type="primary" size="small" @click="changeStatus(t.id,'IN_PROGRESS')">恢复</el-button>
                    <el-button size="small" @click="refreshReadiness(t.id)">刷新材料</el-button>
                  </div>
                </el-card>
              </el-col>
            </el-row>
          </div>
          <el-empty v-else description="输入指令单ID查询或生成部门任务" :image-size="40" />
        </el-card>
      </el-tab-pane>
      <el-tab-pane label="我的任务" name="mytasks">
        <el-card shadow="never">
          <el-form :inline="true" size="small">
            <el-form-item label="部门"><el-select v-model="myDeptFilter" clearable><el-option v-for="d in depts" :key="d.value" :label="d.label" :value="d.value" /></el-select></el-form-item>
            <el-form-item label="状态"><el-select v-model="myStatusFilter" clearable><el-option v-for="s in statuses" :key="s" :label="s" :value="s" /></el-select></el-form-item>
            <el-form-item><el-button @click="loadMyTasks">查询</el-button></el-form-item>
          </el-form>
          <el-table :data="myTasks" stripe size="small">
            <el-table-column prop="department_label" label="部门" width="80" />
            <el-table-column prop="task_name" label="任务" min-width="150" />
            <el-table-column label="状态" width="100"><template #default="{row}"><el-tag :type="statusColor(row.status)" size="small">{{row.status_label}}</el-tag></template></el-table-column>
            <el-table-column label="进度" width="120"><template #default="{row}">{{row.completed_quantity}}/{{row.planned_quantity}}</template></el-table-column>
          </el-table>
        </el-card>
      </el-tab-pane>
    </el-tabs>
    <el-dialog v-model="pauseDialog" title="暂停任务" width="400px"><el-input v-model="pauseReason" type="textarea" :rows="2" placeholder="请输入暂停原因" /><template #footer><el-button @click="pauseDialog=false">取消</el-button><el-button type="primary" @click="doPause">确认暂停</el-button></template></el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import apiClient from '@/api/client'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const canGenerate = computed(() => ['ADMIN','BUSINESS','MANAGEMENT'].includes(auth.userRole))
const activeTab = ref('board')
const depts = [{value:'CUTTING',label:'裁断'},{value:'UPPER',label:'面部'},{value:'BOTTOM',label:'底部'}]
const statuses = ['PLANNED','WAITING_MATERIAL','READY','IN_PROGRESS','PAUSED','COMPLETED','CANCELLED']

const taskSheetId = ref(''); const tasks = ref<any[]>([]); const groupRevisionWarning = ref(false)
const myTasks = ref<any[]>([]); const myDeptFilter = ref(''); const myStatusFilter = ref('')
const pauseDialog = ref(false); const pauseReason = ref(''); const pauseTaskId = ref('')

function statusColor(s: string) { const m: any = {PLANNED:'info',WAITING_MATERIAL:'',READY:'success',IN_PROGRESS:'warning',PAUSED:'danger',COMPLETED:'success',CANCELLED:'info'}; return m[s]||'info' }
function canOperate(t: any) { if (auth.userRole === 'ADMIN') return true; if (['CUTTING','UPPER','BOTTOM'].includes(auth.userRole)) { const m: any = {CUTTING:'CUTTING',UPPER:'UPPER',BOTTOM:'BOTTOM'}; return t.department === m[auth.userRole] } return ['ADMIN','BUSINESS','MANAGEMENT'].includes(auth.userRole) }

async function loadTasks() { if(!taskSheetId.value) return; try {const r=await apiClient.get(`/api/v1/instruction-sheets/${taskSheetId.value}/tasks`); tasks.value=r.data.tasks; groupRevisionWarning.value=r.data.revision_warning} catch {tasks.value=[]} }
async function generateTasks() { if(!taskSheetId.value) return; try {const r=await apiClient.post(`/api/v1/instruction-sheets/${taskSheetId.value}/tasks/generate`); tasks.value=r.data.tasks; ElMessage.success('已生成3个部门任务')} catch {} }
async function changeStatus(id: string, s: string) { try {await apiClient.post(`/api/v1/department-tasks/${id}/status`,{status:s}); ElMessage.success('状态已更新'); loadTasks() } catch {} }
function openPause(t: any) { pauseTaskId.value = t.id; pauseReason.value = ''; pauseDialog.value = true }
async function doPause() { if(!pauseReason.value.trim()){ElMessage.warning('请填写暂停原因');return}; try {await apiClient.post(`/api/v1/department-tasks/${pauseTaskId.value}/status`,{status:'PAUSED',pause_reason:pauseReason.value}); ElMessage.success('已暂停'); pauseDialog.value=false; loadTasks() } catch {} }
async function refreshReadiness(id: string) { try {await apiClient.post(`/api/v1/department-tasks/${id}/refresh-readiness`); ElMessage.success('已刷新'); loadTasks() } catch {} }
async function loadMyTasks() { const p: any = {}; if(myDeptFilter.value) p.department = myDeptFilter.value; if(myStatusFilter.value) p.status = myStatusFilter.value; try {const r=await apiClient.get('/api/v1/department-tasks',{params:p}); myTasks.value=r.data.items} catch {} }
onMounted(() => loadMyTasks())
</script>
<style scoped>
.tasks-page { max-width: 1400px }
.page-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px }
.page-header h2 { margin: 0; font-size: 20px }
.task-header { display: flex; justify-content: space-between; align-items: center }
.task-body p { margin: 4px 0; font-size: 13px }
.task-actions { display: flex; gap: 4px; flex-wrap: wrap; margin-top: 8px }
</style>
