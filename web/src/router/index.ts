import { createRouter, createWebHistory } from 'vue-router'
import { getToken } from '@/api/client'

const routes = [
  {
    path: '/login',
    name: 'Login',
    component: () => import('@/views/Login.vue'),
    meta: { title: '登录', requiresAuth: false },
  },
  {
    path: '/',
    component: () => import('@/layouts/MainLayout.vue'),
    meta: { requiresAuth: true },
    children: [
      {
        path: '',
        name: 'Home',
        component: () => import('@/views/Home.vue'),
        meta: { title: '首页' },
      },
      {
        path: 'customers',
        name: 'Customers',
        component: () => import('@/views/Customers.vue'),
        meta: { title: '客户资料' },
      },
      {
        path: 'development',
        name: 'Development',
        component: () => import('@/views/Development.vue'),
        meta: { title: '开发款' },
      },
      {
        path: 'instructions',
        name: 'Instructions',
        component: () => import('@/views/Instructions.vue'),
        meta: { title: '指令单' },
      },
      {
        path: 'materials',
        name: 'Materials',
        component: () => import('@/views/Materials.vue'),
        meta: { title: '材料' },
      },
      {
        path: 'tasks',
        name: 'Tasks',
        component: () => import('@/views/Tasks.vue'),
        meta: { title: '部门任务' },
      },
      {
        path: 'exceptions',
        name: 'Exceptions',
        component: () => import('@/views/Exceptions.vue'),
        meta: { title: '异常' },
      },
      {
        path: 'summary',
        name: 'Summary',
        component: () => import('@/views/Summary.vue'),
        meta: { title: '管理摘要' },
      },
    ],
  },
  {
    path: '/:pathMatch(.*)*',
    redirect: '/',
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: () => ({ top: 0 }),
})

// Basic route guard — placeholder, not full auth
router.beforeEach((to) => {
  if (to.meta.requiresAuth !== false && !getToken()) {
    return {
      path: '/login',
      query: to.fullPath === '/' ? undefined : { redirect: to.fullPath },
    }
  }

  if (to.path === '/login' && getToken()) {
    return '/'
  }

  return true
})

export default router
