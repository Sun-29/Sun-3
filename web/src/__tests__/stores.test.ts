import { describe, it, expect, beforeEach } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { useAppStore, useAuthStore } from '@/stores'

describe('useAppStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('should have correct initial state', () => {
    const store = useAppStore()
    expect(store.isLoggedIn).toBe(false)
    expect(store.username).toBe('')
  })

  it('should set login state', () => {
    const store = useAppStore()
    store.setLogin('testuser')
    expect(store.isLoggedIn).toBe(true)
    expect(store.username).toBe('testuser')
  })

  it('should clear login state on logout', () => {
    const store = useAppStore()
    store.setLogin('testuser')
    store.setLogout()
    expect(store.isLoggedIn).toBe(false)
    expect(store.username).toBe('')
  })
})

describe('useAuthStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    localStorage.clear()
  })

  it('should have correct initial state', () => {
    const store = useAuthStore()
    expect(store.isAuthenticated).toBe(false)
    expect(store.currentUser).toBeNull()
    expect(store.accessToken).toBeNull()
    expect(store.refreshToken).toBeNull()
    expect(store.userRole).toBe('')
    expect(store.userDisplayName).toBe('')
  })

  it('clearSession should reset all state', () => {
    const store = useAuthStore()
    store.clearSession()
    expect(store.isAuthenticated).toBe(false)
    expect(store.currentUser).toBeNull()
    expect(store.accessToken).toBeNull()
    expect(store.refreshToken).toBeNull()
  })
})
