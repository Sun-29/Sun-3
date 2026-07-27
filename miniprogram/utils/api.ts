/**
 * API request wrapper for WeChat miniprogram.
 *
 * Features:
 * - Token storage and retrieval
 * - 401 handling (clear token + redirect to login)
 * - Network failure toast
 * - Loading state (optional)
 * - Duplicate-submission guard
 */

import { getApiBaseUrl, API_V1_PREFIX } from './config'

// ============ Token helpers ============

const TOKEN_KEY = 'access_token'

export function getToken(): string {
  return wx.getStorageSync(TOKEN_KEY) || ''
}

export function setToken(token: string): void {
  wx.setStorageSync(TOKEN_KEY, token)
}

export function clearToken(): void {
  wx.removeStorageSync(TOKEN_KEY)
}

// ============ Duplicate-submission guard ============

const submittingMap = new Map<string, number>()

function isSubmitting(key: string): boolean {
  const lastTime = submittingMap.get(key) || 0
  if (Date.now() - lastTime < 2000) {
    return true
  }
  submittingMap.set(key, Date.now())
  return false
}

function clearSubmitting(key: string): void {
  submittingMap.delete(key)
}

// ============ Request options ============

interface RequestOptions {
  url: string
  method?: 'GET' | 'POST' | 'PUT' | 'DELETE' | 'PATCH'
  data?: any
  header?: Record<string, string>
  showLoading?: boolean
  toastOnError?: boolean
  /** Guard key for duplicate-submission prevention */
  guardKey?: string
}

interface ApiResponse<T = any> {
  code: number
  message: string
  data: T
}

// ============ Core request ============

export function request<T = any>(options: RequestOptions): Promise<ApiResponse<T>> {
  const {
    url,
    method = 'GET',
    data,
    header = {},
    showLoading = true,
    toastOnError = true,
    guardKey,
  } = options

  // Duplicate-submission guard
  if (guardKey && isSubmitting(guardKey)) {
    wx.showToast({ title: '请勿重复提交', icon: 'none' })
    return Promise.reject(new Error('duplicate submission'))
  }

  if (showLoading) {
    wx.showLoading({ title: '加载中...', mask: true })
  }

  const token = getToken()
  const fullUrl = `${getApiBaseUrl()}${API_V1_PREFIX}${url}`

  return new Promise((resolve, reject) => {
    wx.request({
      url: fullUrl,
      method,
      data,
      header: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...header,
      },
      success(res) {
        if (res.statusCode === 401) {
          clearToken()
          if (toastOnError) {
            wx.showToast({ title: '登录已过期', icon: 'none' })
          }
          wx.reLaunch({ url: '/pages/login/login' })
          reject(new Error('unauthorized'))
          return
        }

        if (res.statusCode >= 200 && res.statusCode < 300) {
          resolve(res.data as ApiResponse<T>)
        } else if (res.statusCode >= 500) {
          if (toastOnError) {
            wx.showToast({ title: '服务器错误', icon: 'none' })
          }
          reject(new Error(`server error: ${res.statusCode}`))
        } else {
          const msg = (res.data as any)?.message || (res.data as any)?.detail || '请求失败'
          if (toastOnError) {
            wx.showToast({ title: msg, icon: 'none' })
          }
          reject(new Error(msg))
        }
      },
      fail(err) {
        if (toastOnError) {
          wx.showToast({ title: '网络连接失败', icon: 'none' })
        }
        reject(err)
      },
      complete() {
        if (guardKey) clearSubmitting(guardKey)
        if (showLoading) wx.hideLoading()
      },
    })
  })
}

// ============ Health check example ============

export function checkHealth(): Promise<ApiResponse<{
  status: string
  app_name: string
  version: string
  environment: string
}>> {
  return request({ url: '/health', showLoading: false })
}
