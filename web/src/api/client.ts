import axios, { type AxiosInstance, type AxiosError } from 'axios'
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

// ============ Token helpers ============

const TOKEN_KEY = 'shoeodm_access_token'

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}

export function setToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token)
}

export function clearToken(): void {
  localStorage.removeItem(TOKEN_KEY)
}

// ============ Interceptors ============

let globalRouter: Router | null = null

export function setupAxiosInterceptors(router: Router): void {
  globalRouter = router

  // Request interceptor — attach token
  apiClient.interceptors.request.use((config) => {
    const token = getToken()
    if (token) {
      config.headers.Authorization = `Bearer ${token}`
    }
    return config
  })

  // Response interceptor — unified error handling
  apiClient.interceptors.response.use(
    (response) => response,
    (error: AxiosError<{ detail?: string; message?: string }>) => {
      if (error.response) {
        const status = error.response.status
        const msg =
          error.response.data?.detail ||
          error.response.data?.message ||
          error.message

        if (status === 401) {
          clearToken()
          ElMessage.error('登录已过期，请重新登录')
          // Redirect to login — delay to let Message show
          setTimeout(() => {
            globalRouter?.push('/login')
          }, 1000)
        } else if (status >= 500) {
          ElMessage.error('服务器错误，请稍后重试')
        } else {
          ElMessage.error(msg || '请求失败')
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
