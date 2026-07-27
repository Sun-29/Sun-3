// app.ts — WeChat Miniprogram Entry
App<IAppOption>({
  globalData: {
    token: '',
    apiBaseUrl: 'http://localhost:8000',
  },

  onLaunch() {
    // Check stored token
    const token = wx.getStorageSync('access_token')
    if (token) {
      this.globalData.token = token
    }
    console.log('[App] 小程序启动')
  },
})
