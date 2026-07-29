// pages/development/detail/detail.ts — 开发款详情

import { request } from '../../../utils/api'
import { getUserRole } from '../../../utils/auth'

const STATUS_LABELS: Record<string, string> = {
  DRAFT: '草稿',
  PENDING_CONFIRMATION: '等待确认',
  READY_FOR_INSTRUCTION: '可生成指令单',
  ON_HOLD: '暂停',
  CANCELLED: '已取消',
}

// Status transitions for BUSINESS role
const BUSINESS_TRANSITIONS: Record<string, string[]> = {
  DRAFT: ['PENDING_CONFIRMATION'],
  PENDING_CONFIRMATION: ['DRAFT', 'READY_FOR_INSTRUCTION'],
  READY_FOR_INSTRUCTION: [],
  ON_HOLD: [],
  CANCELLED: [],
}

interface DevDetail {
  id: string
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
  owner_display_name: string | null
  status: string
  status_label: string
  blocked_reason: string | null
  is_blocked: boolean
  created_at: string | null
}

interface SourceItem {
  id: string
  source_type: string
  original_filename: string | null
  external_reference: string | null
  notes: string | null
  created_at: string | null
}

Page({
  data: {
    item: null as DevDetail | null,
    sources: [] as SourceItem[],
    loading: true,
    userRole: '',
    canOperate: false,
    transitions: [] as string[],
    showStatusPicker: false,
    selectedStatus: '',
    statusOptions: [] as { value: string; label: string }[],
    statusSubmitting: false,
  },

  onLoad(options: { id?: string }) {
    const role = getUserRole()
    this.setData({ userRole: role })
    if (options.id) {
      this.loadDetail(options.id)
    }
  },

  async loadDetail(id: string) {
    this.setData({ loading: true })
    try {
      const item = await request<DevDetail>({
        url: `/development-items/${id}`,
        method: 'GET',
        showLoading: true,
      })

      const sourcesRes = await request<{ items: SourceItem[] }>({
        url: `/development-items/${id}/sources`,
        method: 'GET',
        showLoading: false,
        toastOnError: false,
      })

      const canOperate = this.data.userRole === 'BUSINESS'
      const currentTransitions = BUSINESS_TRANSITIONS[item.status] || []
      const options = currentTransitions.map((s) => ({
        value: s,
        label: STATUS_LABELS[s] || s,
      }))

      this.setData({
        item,
        sources: sourcesRes.items || [],
        loading: false,
        canOperate,
        transitions: currentTransitions,
        statusOptions: options,
      })
    } catch {
      this.setData({ loading: false })
      wx.showToast({ title: '加载失败', icon: 'none' })
    }
  },

  // Status operation for BUSINESS
  onStatusTap() {
    if (!this.data.canOperate || this.data.statusOptions.length === 0) return
    this.setData({ showStatusPicker: true })
  },

  onStatusSelect(e: any) {
    const status = e.currentTarget.dataset.status
    this.setData({ selectedStatus: status, showStatusPicker: false })
    this.confirmStatusChange(status)
  },

  onCancelPicker() {
    this.setData({ showStatusPicker: false })
  },

  async confirmStatusChange(newStatus: string) {
    if (!this.data.item) return

    this.setData({ statusSubmitting: true })
    try {
      const payload: Record<string, string> = { status: newStatus }
      await request({
        url: `/development-items/${this.data.item.id}/status`,
        method: 'POST',
        data: payload,
        showLoading: true,
        guardKey: 'status-change',
      })

      wx.showToast({ title: '状态已更新', icon: 'success' })
      this.loadDetail(this.data.item.id)
    } catch {
      // Error handled by request wrapper
    } finally {
      this.setData({ statusSubmitting: false })
    }
  },

  formatDate(dateStr: string | null): string {
    if (!dateStr) return '-'
    return dateStr.split('T')[0]
  },
})
