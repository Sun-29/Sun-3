// pages/login/login.ts — 登录占位页
import { request, setToken } from '../../utils/api'

Page({
  data: {
    username: '',
    password: '',
    loading: false,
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
    if (!username || !password) {
      wx.showToast({ title: '请输入用户名和密码', icon: 'none' })
      return
    }

    this.setData({ loading: true })

    try {
      const res = await request<{ access_token: string; token_type: string }>({
        url: '/auth/login',
        method: 'POST',
        data: { username, password },
        showLoading: false,
        guardKey: 'login',
      })
      setToken(res.data.access_token)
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
