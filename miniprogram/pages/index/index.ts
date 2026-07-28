// pages/index/index.ts — 首页（根据角色显示入口）
import { checkHealth } from '../../utils/api'
import {
  isLoggedIn,
  getCurrentUser,
  logout,
  getUserRole,
  getDisplayName,
  getRoleLabel,
  type UserInfo,
} from '../../utils/auth'

// Role-based entry configuration
interface EntryItem {
  key: string
  label: string
  icon: string
  url: string
  roles: string[]
}

const ALL_ENTRIES: EntryItem[] = [
  { key: 'todo', label: '我的待办', icon: '📋', url: '/pages/todo/todo', roles: ['ADMIN', 'MANAGEMENT', 'BUSINESS', 'MATERIAL', 'CUTTING', 'UPPER', 'BOTTOM'] },
  { key: 'development', label: '开发款', icon: '👟', url: '/pages/development/development', roles: ['ADMIN', 'MANAGEMENT', 'BUSINESS', 'MATERIAL', 'CUTTING', 'UPPER', 'BOTTOM'] },
  { key: 'material-arrival', label: '材料到货', icon: '📦', url: '/pages/material-arrival/material-arrival', roles: ['ADMIN', 'MATERIAL'] },
  { key: 'cutting-task', label: '裁断任务', icon: '✂️', url: '/pages/cutting-task/cutting-task', roles: ['ADMIN', 'CUTTING'] },
  { key: 'upper-task', label: '面部任务', icon: '🧵', url: '/pages/upper-task/upper-task', roles: ['ADMIN', 'UPPER'] },
  { key: 'bottom-task', label: '底部任务', icon: '🔧', url: '/pages/bottom-task/bottom-task', roles: ['ADMIN', 'BOTTOM'] },
  { key: 'exceptions', label: '异常', icon: '⚠️', url: '/pages/exceptions/exceptions', roles: ['ADMIN', 'MANAGEMENT', 'BUSINESS', 'MATERIAL', 'CUTTING', 'UPPER', 'BOTTOM'] },
]

Page({
  data: {
    // User
    userDisplayName: '',
    userRoleLabel: '',
    isLoggedIn: false,

    // Health
    healthStatus: '',
    healthApp: '',
    healthVersion: '',
    healthEnv: '',
    loading: true,

    // Entries
    entries: [] as EntryItem[],
  },

  onLoad() {
    this.loadUser()
    this.fetchHealth()
  },

  onShow() {
    this.loadUser()
  },

  loadUser() {
    if (isLoggedIn()) {
      const user = getCurrentUser()
      this.setData({
        isLoggedIn: true,
        userDisplayName: user?.display_name || '',
        userRoleLabel: user?.role_label || '',
        entries: ALL_ENTRIES.filter((e) => e.roles.includes(getUserRole())),
      })
    } else {
      this.setData({
        isLoggedIn: false,
        userDisplayName: '',
        userRoleLabel: '',
        entries: [],
      })
    }
  },

  async fetchHealth() {
    try {
      const res = await checkHealth()
      this.setData({
        healthStatus: res.status,
        healthApp: res.app_name,
        healthVersion: res.version,
        healthEnv: res.environment,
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

  goToLogin() {
    wx.navigateTo({ url: '/pages/login/login' })
  },

  async handleLogout() {
    wx.showModal({
      title: '退出登录',
      content: '确定要退出登录吗？',
      success: async (res) => {
        if (res.confirm) {
          await logout()
          this.loadUser()
          wx.showToast({ title: '已退出', icon: 'none' })
        }
      },
    })
  },
})
