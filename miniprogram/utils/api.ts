/**
 * API request wrapper for WeChat miniprogram.
 *
 * Features:
 * - Token storage and retrieval
 * - 401 auto-refresh with retry queue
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

// ============ 401 refresh queue ============

let isRefreshing = false
let refreshQueue: Array<{
  resolve: (token: string) => void
  reject: (err: unknown) => void
}> = []

function queueRefresh(token: string | null, error: unknown | null) {
  refreshQueue.forEach((p) => {
    if (error) p.reject(error)
    else p.resolve(token!)
  })
  refreshQueue = []
}

async function tryRefreshToken(): Promise<string> {
  const refreshToken = wx.getStorageSync('refresh_token')
  if (!refreshToken) {
    throw new Error('No refresh token')
  }

  return new Promise<string>((resolve, reject) => {
    wx.request({
      url: `${getApiBaseUrl()}${API_V1_PREFIX}/auth/refresh`,
      method: 'POST',
      data: { refresh_token: refreshToken },
      header: { 'Content-Type': 'application/json' },
      success(res) {
        if (res.statusCode === 200) {
          const data = res.data as any
          setToken(data.access_token)
          wx.setStorageSync('refresh_token', data.refresh_token)
          resolve(data.access_token)
        } else {
          reject(new Error('Refresh failed'))
        }
      },
      fail(err) {
        reject(err)
      },
    })
  })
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
  /** Internal: whether this is a retry after refresh */
  _retry?: boolean
}

// ============ Core request ============

export function request<T = unknown>(options: RequestOptions): Promise<T> {
  const {
    url,
    method = 'GET',
    data,
    header = {},
    showLoading = true,
    toastOnError = true,
    guardKey,
    _retry = false,
  } = options

  // Duplicate-submission guard (only for non-retry)
  if (!_retry && guardKey && isSubmitting(guardKey)) {
    wx.showToast({ title: '请勿重复提交', icon: 'none' })
    return Promise.reject(new Error('duplicate submission'))
  }

  if (showLoading && !_retry) {
    wx.showLoading({ title: '加载中...', mask: true })
  }

  const token = getToken()
  const fullUrl = `${getApiBaseUrl()}${API_V1_PREFIX}${url}`
  const isAuthEndpoint = url.startsWith('/auth/')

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
        // 401 handling with refresh retry
        if (res.statusCode === 401 && !_retry && !isAuthEndpoint) {
          if (isRefreshing) {
            // Queue this request
            refreshQueue.push({
              resolve: (newToken: string) => {
                // Retry with new token
                request<T>({
                  ...options,
                  _retry: true,
                  header: {
                    ...header,
                    Authorization: `Bearer ${newToken}`,
                  },
                })
                  .then(resolve)
                  .catch(reject)
              },
              reject,
            })
            return
          }

          isRefreshing = true

          tryRefreshToken()
            .then((newToken) => {
              queueRefresh(newToken, null)
              // Retry original request
              request<T>({
                ...options,
                _retry: true,
                header: {
                  ...header,
                  Authorization: `Bearer ${newToken}`,
                },
              })
                .then(resolve)
                .catch(reject)
            })
            .catch((err) => {
              queueRefresh(null, err)
              clearToken()
              wx.removeStorageSync('refresh_token')
              wx.removeStorageSync('current_user')
              if (toastOnError) {
                wx.showToast({ title: '登录已过期', icon: 'none' })
              }
              wx.reLaunch({ url: '/pages/login/login' })
              reject(new Error('unauthorized'))
            })
            .finally(() => {
              isRefreshing = false
            })
          return
        }

        if (res.statusCode >= 200 && res.statusCode < 300) {
          resolve(res.data as T)
        } else if (res.statusCode >= 500) {
          if (toastOnError) {
            wx.showToast({ title: '服务器错误', icon: 'none' })
          }
          reject(new Error(`server error: ${res.statusCode}`))
        } else {
          const respData = res.data as any
          const detail = respData?.detail
          const msg =
            (typeof detail === 'object' ? detail?.message : detail) ||
            respData?.message ||
            '请求失败'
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
        if (guardKey && !_retry) clearSubmitting(guardKey)
        if (showLoading && !_retry) wx.hideLoading()
      },
    })
  })
}

// ============ Health check ============

export function checkHealth(): Promise<{
  status: string
  app_name: string
  version: string
  environment: string
}> {
  return request({ url: '/health', showLoading: false })
}
