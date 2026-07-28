import { defineStore } from 'pinia'
import { ref } from 'vue'

export const useAppStore = defineStore('app', () => {
  const isLoggedIn = ref(false)
  const username = ref('')

  function setLogin(user: string) {
    isLoggedIn.value = true
    username.value = user
  }

  function setLogout() {
    isLoggedIn.value = false
    username.value = ''
  }

  return {
    isLoggedIn,
    username,
    setLogin,
    setLogout,
  }
})

// Re-export auth store
export { useAuthStore } from './auth'
