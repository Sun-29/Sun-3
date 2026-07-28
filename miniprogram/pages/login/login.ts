// pages/login/login.ts — 正式登录页
import { login, isLoggedIn } from '../../utils/auth'

Page({
  data: {
    username: '',
    password: '',
    loading: false,
  },

  onLoad() {
    // Already logged in → go to home
    if (isLoggedIn()) {
      wx.reLaunch({ url: '/pages/index/index' })
    }
  },

  onUsernameInput(e: WechatMiniprogram.Input) {
    this.setData({ username: e.detail.value })
  },

  onPasswordInput(e: WechatMiniprogram.Input) {
    this.setData({ password: e.detail.value })
  },

  async handleLogin() {
    const { username, password, loading } = this.data
    if (loading) return

    const trimmed = username.trim()
    if (!trimmed || !password) {
      wx.showToast({ title: '请输入用户名和密码', icon: 'none' })
      return
    }

    this.setData({ loading: true })

    try {
      await login(trimmed, password)
      wx.showToast({ title: '登录成功', icon: 'success' })
      setTimeout(() => {
        wx.reLaunch({ url: '/pages/index/index' })
      }, 1000)
    } catch {
      // Error already shown by request wrapper
    } finally {
      this.setData({ loading: false })
    }
  },
})
