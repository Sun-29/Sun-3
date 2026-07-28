import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import zhCn from 'element-plus/dist/locale/zh-cn.mjs'
import * as ElementPlusIconsVue from '@element-plus/icons-vue'

import App from './App.vue'
import router from './router'
import { setupAxiosInterceptors } from './api/client'

const app = createApp(App)

// Pinia
const pinia = createPinia()
app.use(pinia)

// Router
app.use(router)

// Element Plus
app.use(ElementPlus, { locale: zhCn })

// Register all Element Plus icons
for (const [key, component] of Object.entries(ElementPlusIconsVue)) {
  app.component(key, component)
}

// Setup API interceptors
setupAxiosInterceptors(router)

// Restore session from localStorage
import { useAuthStore } from './stores/auth'
const authStore = useAuthStore()
authStore.restoreSession().then(() => {
  // Session restored or cleared — app is ready
})

app.mount('#app')
