<template>
  <div class="login-container">
    <el-card class="login-card">
      <template #header>
        <h2 class="login-title">鞋类ODM开发协同系统</h2>
      </template>
      <el-form
        ref="formRef"
        :model="form"
        label-position="top"
        @submit.prevent="handleLogin"
      >
        <el-form-item label="用户名" required>
          <el-input v-model="form.username" placeholder="请输入用户名" />
        </el-form-item>
        <el-form-item label="密码" required>
          <el-input
            v-model="form.password"
            type="password"
            placeholder="请输入密码"
            show-password
          />
        </el-form-item>
        <el-form-item>
          <el-button
            type="primary"
            native-type="submit"
            :loading="loading"
            style="width: 100%"
          >
            登录
          </el-button>
        </el-form-item>
      </el-form>
      <el-divider />
      <p class="login-hint">
        当前为开发环境占位登录页<br />
        用户名/密码: admin/admin
      </p>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import apiClient, { setToken } from '@/api/client'
import { useAppStore } from '@/stores'
import { ElMessage } from 'element-plus'

const router = useRouter()
const store = useAppStore()
const loading = ref(false)

const form = reactive({
  username: '',
  password: '',
})

async function handleLogin() {
  loading.value = true
  try {
    const res = await apiClient.post('/api/v1/auth/login', {
      username: form.username,
      password: form.password,
    })
    setToken(res.data.access_token)
    store.setLogin(form.username)
    ElMessage.success('登录成功')
    router.push('/')
  } catch {
    // Error is already handled by interceptor
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-container {
  display: flex;
  justify-content: center;
  align-items: center;
  height: 100vh;
  background: #f0f2f5;
}

.login-card {
  width: 400px;
  max-width: 90vw;
}

.login-title {
  text-align: center;
  margin: 0;
  font-size: 20px;
}

.login-hint {
  text-align: center;
  color: #999;
  font-size: 13px;
  margin: 0;
}
</style>
