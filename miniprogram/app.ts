// app.ts — WeChat Miniprogram Entry
App<IAppOption>({
  globalData: {
    token: '',
    apiBaseUrl: 'http://localhost:8000',
  },

  onLaunch() {
    // Restore session from storage
    const token = wx.getStorageSync('access_token')
    if (token) {
      this.globalData.token = token
    }
    console.log('[App] 小程序启动')
  },
})
