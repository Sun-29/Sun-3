import axios, { type AxiosInstance, type AxiosError, type InternalAxiosRequestConfig } from 'axios'
import { ElMessage } from 'element-plus'
import type { Router } from 'vue-router'

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'

const apiClient: AxiosInstance = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json',
  },
})

// ============ Legacy token helpers (for non-store use) ============

const ACCESS_TOKEN_KEY = 'shoeodm_access_token'

export function getToken(): string | null {
  return localStorage.getItem(ACCESS_TOKEN_KEY)
}

export function setToken(token: string): void {
  localStorage.setItem(ACCESS_TOKEN_KEY, token)
}

export function clearToken(): void {
  localStorage.removeItem(ACCESS_TOKEN_KEY)
}

// ============ Interceptors ============

let globalRouter: Router | null = null
let failedQueue: Array<{
  resolve: (token: string) => void
  reject: (err: unknown) => void
}> = []
let isRefreshing = false

function processQueue(error: unknown, token: string | null = null) {
  failedQueue.forEach((prom) => {
    if (error) {
      prom.reject(error)
    } else {
      prom.resolve(token!)
    }
  })
  failedQueue = []
}

export function setupAxiosInterceptors(router: Router): void {
  globalRouter = router

  // Request interceptor — attach token from store or localStorage
  apiClient.interceptors.request.use((config) => {
    const token = getToken()
    if (token) {
      config.headers.Authorization = `Bearer ${token}`
    }
    return config
  })

  // Response interceptor — handle 401 with refresh retry
  apiClient.interceptors.response.use(
    (response) => response,
    async (error: AxiosError<{ detail?: { code?: string; message?: string }; message?: string; code?: string }>) => {
      const originalRequest = error.config as InternalAxiosRequestConfig & { _retry?: boolean }

      if (error.response?.status === 401 && !originalRequest._retry) {
        // Don't try to refresh if it's already a refresh/auth request
        const isAuthEndpoint = originalRequest.url?.includes('/api/v1/auth/')

        if (isAuthEndpoint) {
          // Auth endpoints failing with 401 — just reject
          return Promise.reject(error)
        }

        if (isRefreshing) {
          // Queue this request until refresh completes
          return new Promise((resolve, reject) => {
            failedQueue.push({
              resolve: (token: string) => {
                originalRequest.headers.Authorization = `Bearer ${token}`
                resolve(apiClient(originalRequest))
              },
              reject,
            })
          })
        }

        isRefreshing = true
        originalRequest._retry = true

        try {
          const refreshToken = localStorage.getItem('shoeodm_refresh_token')
          if (!refreshToken) {
            throw new Error('No refresh token')
          }

          const refreshResponse = await axios.post(
            `${API_BASE_URL}/api/v1/auth/refresh`,
            { refresh_token: refreshToken },
          )

          const newAccessToken = refreshResponse.data.access_token
          const newRefreshToken = refreshResponse.data.refresh_token

          setToken(newAccessToken)
          localStorage.setItem('shoeodm_refresh_token', newRefreshToken)

          processQueue(null, newAccessToken)

          originalRequest.headers.Authorization = `Bearer ${newAccessToken}`
          return apiClient(originalRequest)
        } catch (refreshError) {
          processQueue(refreshError, null)
          clearToken()
          localStorage.removeItem('shoeodm_refresh_token')
          localStorage.removeItem('shoeodm_current_user')
          ElMessage.error('登录已过期，请重新登录')
          setTimeout(() => {
            globalRouter?.push('/login')
          }, 1000)
          return Promise.reject(refreshError)
        } finally {
          isRefreshing = false
        }
      }

      // Non-401 errors
      if (error.response) {
        const status = error.response.status
        const detail = error.response.data?.detail
        const msg =
          (typeof detail === 'object' ? detail?.message : detail) ||
          error.response.data?.message ||
          error.message

        if (status >= 500) {
          ElMessage.error('服务器错误，请稍后重试')
        } else if (status === 403) {
          ElMessage.error(typeof msg === 'string' ? msg : '无权限访问')
        } else if (status !== 401) {
          ElMessage.error(typeof msg === 'string' ? msg : '请求失败')
        }
      } else if (error.request) {
        ElMessage.error('网络连接失败，请检查网络')
      } else {
        ElMessage.error('请求配置错误')
      }

      return Promise.reject(error)
    }
  )
}

export default apiClient
