/**
 * API Configuration
 *
 * 开发环境API地址集中配置。
 * 生产环境地址通过小程序后台或环境判断切换，不得硬编码在各页面。
 */

// Default to local dev server; override for production
const DEV_API_BASE_URL = 'http://localhost:8000'
const PROD_API_BASE_URL = '' // 上线前配置

export function getApiBaseUrl(): string {
  // Use account info or env to decide — placeholder for now
  const accountInfo = wx.getAccountInfoSync?.()
  if (accountInfo && accountInfo.miniProgram.envVersion !== 'develop') {
    return PROD_API_BASE_URL || DEV_API_BASE_URL
  }
  return DEV_API_BASE_URL
}

export const API_V1_PREFIX = '/api/v1'
