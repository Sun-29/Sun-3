// pages/development/development.ts — 开发款列表

import { request } from '../../utils/api'
import { getUserRole } from '../../utils/auth'

const STATUS_TABS = [
  { key: '', label: '全部' },
  { key: 'DRAFT', label: '草稿' },
  { key: 'PENDING_CONFIRMATION', label: '等待确认' },
  { key: 'READY_FOR_INSTRUCTION', label: '可生成指令单' },
  { key: 'ON_HOLD', label: '暂停' },
]

interface DevItem {
  id: string
  customer_name: string | null
  customer_code: string | null
  display_style_no: string
  internal_style_no: string
  customer_style_no: string | null
  status: string
  status_label: string
  target_date: string | null
  blocked_reason: string | null
  is_blocked: boolean
  owner_display_name: string | null
  sample_quantity: number
}

Page({
  data: {
    tabs: STATUS_TABS,
    activeTab: '',
    items: [] as DevItem[],
    loading: false,
    hasMore: true,
    page: 1,
    pageSize: 20,
    total: 0,
  },

  onLoad() {
    this.loadData()
  },

  onShow() {
    // Reload when returning from detail page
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

  // Switch status tab
  onTabChange(e: any) {
    const key = e.currentTarget.dataset.key
    if (key !== this.data.activeTab) {
      this.setData({ activeTab: key, page: 1, items: [], hasMore: true })
      this.loadData()
    }
  },

  // Navigate to detail
  onItemTap(e: any) {
    const id = e.currentTarget.dataset.id
    wx.navigateTo({ url: `/pages/development/detail/detail?id=${id}` })
  },

  // Load data
  async loadData(append: boolean = false) {
    if (this.data.loading) return
    this.setData({ loading: true })

    const targetPage = append ? this.data.page + 1 : 1

    try {
      const params: Record<string, any> = {
        page: targetPage,
        page_size: this.data.pageSize,
      }
      if (this.data.activeTab) {
        params.status = this.data.activeTab
      }

      const res = await request<{
        items: DevItem[]
        total: number
        page: number
        page_size: number
        total_pages: number
      }>({
        url: '/development-items',
        method: 'GET',
        data: params,
        showLoading: !append,
        toastOnError: true,
      })

      const newItems = append ? [...this.data.items, ...res.items] : res.items
      const hasMore = newItems.length < res.total

      this.setData({
        items: newItems,
        total: res.total,
        page: targetPage,
        hasMore,
        loading: false,
      })
    } catch {
      this.setData({ loading: false })
    }
  },

  // Format date
  formatDate(dateStr: string | null): string {
    if (!dateStr) return '-'
    return dateStr.split('T')[0]
  },
})
