/**
 * Centralized authentication store.
 *
 * Manages:
 * - access_token / refresh_token (localStorage)
 * - current user info
 * - login / logout / refresh flow
 * - 401 refresh queue (prevents concurrent refresh storms)
 */

import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import apiClient from '@/api/client'

// ============ Types ============

export interface UserInfo {
  id: string
  username: string
  display_name: string
  role: string
  role_label: string
  is_active: boolean
  last_login_at: string | null
  created_at: string | null
}

interface LoginResponse {
  access_token: string
  refresh_token: string
  token_type: string
  expires_in: number
  user: UserInfo
}

interface RefreshResponse {
  access_token: string
  refresh_token: string
  token_type: string
  expires_in: number
}

// ============ Storage keys ============

const ACCESS_TOKEN_KEY = 'shoeodm_access_token'
const REFRESH_TOKEN_KEY = 'shoeodm_refresh_token'
const USER_KEY = 'shoeodm_current_user'

// ============ Token helpers ============

function getStoredAccessToken(): string | null {
  return localStorage.getItem(ACCESS_TOKEN_KEY)
}

function setStoredAccessToken(token: string): void {
  localStorage.setItem(ACCESS_TOKEN_KEY, token)
}

function getStoredRefreshToken(): string | null {
  return localStorage.getItem(REFRESH_TOKEN_KEY)
}

function setStoredRefreshToken(token: string): void {
  localStorage.setItem(REFRESH_TOKEN_KEY, token)
}

function getStoredUser(): UserInfo | null {
  const raw = localStorage.getItem(USER_KEY)
  if (!raw) return null
  try {
    return JSON.parse(raw)
  } catch {
    return null
  }
}

function setStoredUser(user: UserInfo): void {
  localStorage.setItem(USER_KEY, JSON.stringify(user))
}

function clearStorage(): void {
  localStorage.removeItem(ACCESS_TOKEN_KEY)
  localStorage.removeItem(REFRESH_TOKEN_KEY)
  localStorage.removeItem(USER_KEY)
}

// ============ 401 refresh queue ============

let isRefreshing = false
let refreshQueue: Array<{
  resolve: (token: string) => void
  reject: (err: unknown) => void
}> = []

// ============ Store ============

export const useAuthStore = defineStore('auth', () => {
  // State
  const accessToken = ref<string | null>(getStoredAccessToken())
  const refreshToken = ref<string | null>(getStoredRefreshToken())
  const currentUser = ref<UserInfo | null>(getStoredUser())
  const isLoading = ref(false)

  // Getters
  const isAuthenticated = computed(() => !!accessToken.value && !!currentUser.value)
  const userRole = computed(() => currentUser.value?.role ?? '')
  const userDisplayName = computed(() => currentUser.value?.display_name ?? '')
  const userRoleLabel = computed(() => currentUser.value?.role_label ?? '')

  // Actions
  async function login(username: string, password: string): Promise<void> {
    isLoading.value = true
    try {
      const response = await apiClient.post<LoginResponse>('/api/v1/auth/login', {
        username,
        password,
      })
      const data = response.data

      accessToken.value = data.access_token
      refreshToken.value = data.refresh_token
      currentUser.value = data.user

      setStoredAccessToken(data.access_token)
      setStoredRefreshToken(data.refresh_token)
      setStoredUser(data.user)
    } finally {
      isLoading.value = false
    }
  }

  async function logout(): Promise<void> {
    try {
      if (refreshToken.value) {
        await apiClient.post('/api/v1/auth/logout', {
          refresh_token: refreshToken.value,
        })
      }
    } catch {
      // Ignore errors on logout
    } finally {
      clearSession()
    }
  }

  function clearSession(): void {
    accessToken.value = null
    refreshToken.value = null
    currentUser.value = null
    clearStorage()
  }

  async function fetchCurrentUser(): Promise<void> {
    try {
      const response = await apiClient.get<UserInfo>('/api/v1/auth/me')
      currentUser.value = response.data
      setStoredUser(response.data)
    } catch {
      clearSession()
      throw new Error('Failed to fetch current user')
    }
  }

  /**
   * Refresh the access token using the stored refresh token.
   * Uses a queue to prevent concurrent refresh storms.
   */
  async function refreshAccessToken(): Promise<string> {
    // If already refreshing, queue this request
    if (isRefreshing) {
      return new Promise<string>((resolve, reject) => {
        refreshQueue.push({ resolve, reject })
      })
    }

    isRefreshing = true

    try {
      if (!refreshToken.value) {
        throw new Error('No refresh token available')
      }

      const response = await apiClient.post<RefreshResponse>('/api/v1/auth/refresh', {
        refresh_token: refreshToken.value,
      })

      const newAccessToken = response.data.access_token
      const newRefreshToken = response.data.refresh_token

      accessToken.value = newAccessToken
      refreshToken.value = newRefreshToken

      setStoredAccessToken(newAccessToken)
      setStoredRefreshToken(newRefreshToken)

      // Resolve all queued requests
      for (const item of refreshQueue) {
        item.resolve(newAccessToken)
      }

      return newAccessToken
    } catch (err) {
      // Resolve queued requests with rejection
      for (const item of refreshQueue) {
        item.reject(err)
      }
      clearSession()
      throw err
    } finally {
      isRefreshing = false
      refreshQueue = []
    }
  }

  /** Restore session from localStorage after page refresh */
  async function restoreSession(): Promise<boolean> {
    if (!accessToken.value || !refreshToken.value) {
      return false
    }
    try {
      await fetchCurrentUser()
      return true
    } catch {
      // Token might be expired, try refresh
      try {
        await refreshAccessToken()
        await fetchCurrentUser()
        return true
      } catch {
        clearSession()
        return false
      }
    }
  }

  return {
    // State
    accessToken,
    refreshToken,
    currentUser,
    isLoading,
    // Getters
    isAuthenticated,
    userRole,
    userDisplayName,
    userRoleLabel,
    // Actions
    login,
    logout,
    clearSession,
    fetchCurrentUser,
    refreshAccessToken,
    restoreSession,
  }
})
