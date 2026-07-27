// pages/index/index.ts — 首页
import { checkHealth } from '../../utils/api'

Page({
  data: {
    healthStatus: '',
    healthApp: '',
    healthVersion: '',
    healthEnv: '',
    loading: true,
  },

  onLoad() {
    this.fetchHealth()
  },

  async fetchHealth() {
    try {
      const res = await checkHealth()
      this.setData({
        healthStatus: res.data.status,
        healthApp: res.data.app_name,
        healthVersion: res.data.version,
        healthEnv: res.data.environment,
        loading: false,
      })
    } catch {
      this.setData({
        healthStatus: '连接失败',
        loading: false,
      })
    }
  },

  navigateTo(e: WechatMiniprogram.BaseEvent) {
    const url = e.currentTarget.dataset.url as string
    if (url) {
      wx.navigateTo({ url })
    }
  },
})
