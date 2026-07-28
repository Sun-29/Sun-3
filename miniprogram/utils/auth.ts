/**
 * Centralized authentication module for WeChat miniprogram.
 *
 * Manages:
 * - access_token / refresh_token storage
 * - current user info
 * - login / logout / refresh
 * - 401 retry queue
 */

import { request, setToken, getToken, clearToken } from './api'

// ============ Types ============

export interface UserInfo {
  id: string
  username: string
  display_name: string
  role: string
  role_label: string
  is_active: boolean
  last_login_at: string | null
}

interface LoginResponseData {
  access_token: string
  refresh_token: string
  token_type: string
  expires_in: number
  user: UserInfo
}

// ============ Storage keys ============

const REFRESH_TOKEN_KEY = 'refresh_token'
const USER_KEY = 'current_user'

// ============ Token helpers ============

export function getRefreshToken(): string {
  return wx.getStorageSync(REFRESH_TOKEN_KEY) || ''
}

function setRefreshToken(token: string): void {
  wx.setStorageSync(REFRESH_TOKEN_KEY, token)
}

function clearRefreshToken(): void {
  wx.removeStorageSync(REFRESH_TOKEN_KEY)
}

export function getCurrentUser(): UserInfo | null {
  const raw = wx.getStorageSync(USER_KEY)
  if (!raw) return null
  try {
    return JSON.parse(raw) as UserInfo
  } catch {
    return null
  }
}

function setCurrentUser(user: UserInfo): void {
  wx.setStorageSync(USER_KEY, JSON.stringify(user))
}

function clearCurrentUser(): void {
  wx.removeStorageSync(USER_KEY)
}

// ============ Current user role helpers ============

export function getUserRole(): string {
  const user = getCurrentUser()
  return user?.role || ''
}

export function getDisplayName(): string {
  const user = getCurrentUser()
  return user?.display_name || ''
}

export function getRoleLabel(): string {
  const user = getCurrentUser()
  return user?.role_label || ''
}

// ============ Auth actions ============

/**
 * Login with username and password.
 * Stores tokens and user info on success.
 */
export async function login(username: string, password: string): Promise<UserInfo> {
  const res = await request<LoginResponseData>({
    url: '/auth/login',
    method: 'POST',
    data: { username, password },
    showLoading: true,
    guardKey: 'login',
  })

  setToken(res.access_token)
  setRefreshToken(res.refresh_token)
  setCurrentUser(res.user)

  return res.user
}

/**
 * Logout: revoke refresh token and clear local session.
 */
export async function logout(): Promise<void> {
  try {
    const refreshToken = getRefreshToken()
    if (refreshToken) {
      await request({
        url: '/auth/logout',
        method: 'POST',
        data: { refresh_token: refreshToken },
        showLoading: false,
        toastOnError: false,
      })
    }
  } catch {
    // Ignore errors
  } finally {
    clearToken()
    clearRefreshToken()
    clearCurrentUser()
  }
}

/**
 * Clear all session data (without calling server).
 */
export function clearSession(): void {
  clearToken()
  clearRefreshToken()
  clearCurrentUser()
}

/**
 * Refresh the access token.
 */
export async function refreshAccessToken(): Promise<string> {
  const currentRefreshToken = getRefreshToken()
  if (!currentRefreshToken) {
    throw new Error('No refresh token')
  }

  const res = await request<{
    access_token: string
    refresh_token: string
    expires_in: number
  }>({
    url: '/auth/refresh',
    method: 'POST',
    data: { refresh_token: currentRefreshToken },
    showLoading: false,
    toastOnError: false,
  })

  setToken(res.access_token)
  setRefreshToken(res.refresh_token)

  return res.access_token
}

/**
 * Check if user is logged in.
 */
export function isLoggedIn(): boolean {
  return !!getToken() && !!getCurrentUser()
}
