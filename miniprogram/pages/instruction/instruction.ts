// pages/instruction/instruction.ts

import { request } from '../../utils/api'
import { getUserRole } from '../../utils/auth'

const STATUS_TABS = [
  { key: '', label: '全部' },
  { key: 'IN_REVIEW', label: '待确认' },
  { key: 'CONFIRMED', label: '已确认' },
  { key: 'DRAFT', label: '草稿' },
]

Page({
  data: {
    tabs: STATUS_TABS,
    activeTab: '',
    items: [] as any[],
    loading: false,
    hasMore: true,
    page: 1,
    pageSize: 20,
    total: 0,
    userRole: '',
    showReject: false,
    rejectSheetId: '',
    rejectComment: '',
    rejectSubmitting: false,
  },

  onLoad() {
    this.setData({ userRole: getUserRole() })
    this.loadData()
  },

  onShow() {
    if (this.data.items.length > 0) {
      this.setData({ page: 1, items: [], hasMore: true })
      this.loadData()
    }
  },

  onPullDownRefresh() {
    this.setData({ page: 1, items: [], hasMore: true })
    this.loadData().then(() => wx.stopPullDownRefresh())
  },

  onReachBottom() {
    if (this.data.hasMore && !this.data.loading) {
      this.loadData(true)
    }
  },

  onTabChange(e: any) {
    const key = e.currentTarget.dataset.key
    if (key !== this.data.activeTab) {
      this.setData({ activeTab: key, page: 1, items: [], hasMore: true })
      this.loadData()
    }
  },

  async loadData(append = false) {
    if (this.data.loading) return
    this.setData({ loading: true })
    const targetPage = append ? this.data.page + 1 : 1
    try {
      const params: any = { page: targetPage, page_size: this.data.pageSize }
      if (this.data.activeTab) params.status = this.data.activeTab
      const role = this.data.userRole
      if (!['ADMIN', 'MANAGEMENT', 'BUSINESS'].includes(role)) {
        params.confirmed_only = true
      }
      const res = await request<any>({ url: '/instruction-sheets', data: params, showLoading: !append })
      const newItems = append ? [...this.data.items, ...res.items] : res.items
      this.setData({ items: newItems, total: res.total, page: targetPage, hasMore: newItems.length < res.total, loading: false })
    } catch { this.setData({ loading: false }) }
  },

  // Workflow actions
  onConfirm(e: any) {
    const id = e.currentTarget.dataset.id
    request({ url: `/instruction-sheets/${id}/confirm`, method: 'POST', showLoading: true, guardKey: 'confirm' })
      .then(() => { wx.showToast({ title: '已确认', icon: 'success' }); this.refreshList() })
      .catch(() => {})
  },

  onRejectTap(e: any) {
    const id = e.currentTarget.dataset.id
    this.setData({ showReject: true, rejectSheetId: id, rejectComment: '' })
  },

  onCancelReject() { this.setData({ showReject: false }) },

  onRejectCommentInput(e: any) { this.setData({ rejectComment: e.detail.value }) },

  async doReject() {
    if (!this.data.rejectComment.trim()) { wx.showToast({ title: '请填写驳回意见', icon: 'none' }); return }
    this.setData({ rejectSubmitting: true })
    try {
      await request({ url: `/instruction-sheets/${this.data.rejectSheetId}/reject`, method: 'POST', data: { comment: this.data.rejectComment }, showLoading: true, guardKey: 'reject' })
      wx.showToast({ title: '已驳回', icon: 'success' })
      this.setData({ showReject: false })
      this.refreshList()
    } catch {} finally { this.setData({ rejectSubmitting: false }) }
  },

  refreshList() { this.setData({ page: 1, items: [], hasMore: true }); this.loadData() },
})
