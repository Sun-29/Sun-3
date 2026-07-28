import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { getToken } from '@/api/client'

// Lazy-loaded views
const Login = () => import('@/views/Login.vue')
const MainLayout = () => import('@/layouts/MainLayout.vue')
const Home = () => import('@/views/Home.vue')
const Customers = () => import('@/views/Customers.vue')
const Development = () => import('@/views/Development.vue')
const Instructions = () => import('@/views/Instructions.vue')
const Materials = () => import('@/views/Materials.vue')
const Tasks = () => import('@/views/Tasks.vue')
const Exceptions = () => import('@/views/Exceptions.vue')
const Summary = () => import('@/views/Summary.vue')
const UserManagement = () => import('@/views/UserManagement.vue')
const AuditLogs = () => import('@/views/AuditLogs.vue')

const ALL_ROLES = ['ADMIN', 'MANAGEMENT', 'BUSINESS', 'MATERIAL', 'CUTTING', 'UPPER', 'BOTTOM']

// ============ Role-based menu configuration ============

export interface MenuItem {
  path: string
  title: string
  icon: string
  roles: string[]
}

export const MENU_ITEMS: MenuItem[] = [
  { path: '/', title: '首页', icon: 'HomeFilled', roles: ['ADMIN', 'MANAGEMENT', 'BUSINESS', 'MATERIAL', 'CUTTING', 'UPPER', 'BOTTOM'] },
  { path: '/customers', title: '客户资料', icon: 'UserFilled', roles: ['ADMIN', 'BUSINESS'] },
  { path: '/development', title: '开发款', icon: 'Document', roles: ['ADMIN', 'MANAGEMENT', 'BUSINESS', 'MATERIAL', 'CUTTING', 'UPPER', 'BOTTOM'] },
  { path: '/instructions', title: '指令单', icon: 'Tickets', roles: ['ADMIN', 'BUSINESS'] },
  { path: '/materials', title: '材料', icon: 'Box', roles: ['ADMIN', 'MANAGEMENT', 'BUSINESS', 'MATERIAL'] },
  { path: '/tasks', title: '部门任务', icon: 'List', roles: ['ADMIN', 'MANAGEMENT', 'BUSINESS', 'CUTTING', 'UPPER', 'BOTTOM'] },
  { path: '/exceptions', title: '异常', icon: 'WarningFilled', roles: ['ADMIN', 'MANAGEMENT', 'BUSINESS', 'MATERIAL', 'CUTTING', 'UPPER', 'BOTTOM'] },
  { path: '/summary', title: '管理摘要', icon: 'DataAnalysis', roles: ['ADMIN', 'MANAGEMENT'] },
  { path: '/users', title: '用户管理', icon: 'Setting', roles: ['ADMIN'] },
  { path: '/audit-logs', title: '审计日志', icon: 'DocumentChecked', roles: ['ADMIN'] },
]

// ============ Routes ============

const routes: RouteRecordRaw[] = [
  {
    path: '/login',
    name: 'Login',
    component: Login,
    meta: { title: '登录', requiresAuth: false },
  },
  {
    path: '/',
    component: MainLayout,
    meta: { requiresAuth: true },
    children: [
      { path: '', name: 'Home', component: Home, meta: { title: '首页', roles: ALL_ROLES } },
      { path: 'customers', name: 'Customers', component: Customers, meta: { title: '客户资料', roles: ['ADMIN', 'BUSINESS'] } },
      { path: 'development', name: 'Development', component: Development, meta: { title: '开发款', roles: ALL_ROLES } },
      { path: 'instructions', name: 'Instructions', component: Instructions, meta: { title: '指令单', roles: ['ADMIN', 'BUSINESS'] } },
      { path: 'materials', name: 'Materials', component: Materials, meta: { title: '材料', roles: ['ADMIN', 'MANAGEMENT', 'BUSINESS', 'MATERIAL'] } },
      { path: 'tasks', name: 'Tasks', component: Tasks, meta: { title: '部门任务', roles: ['ADMIN', 'MANAGEMENT', 'BUSINESS', 'CUTTING', 'UPPER', 'BOTTOM'] } },
      { path: 'exceptions', name: 'Exceptions', component: Exceptions, meta: { title: '异常', roles: ALL_ROLES } },
      { path: 'summary', name: 'Summary', component: Summary, meta: { title: '管理摘要', roles: ['ADMIN', 'MANAGEMENT'] } },
      { path: 'users', name: 'UserManagement', component: UserManagement, meta: { title: '用户管理', roles: ['ADMIN'] } },
      { path: 'audit-logs', name: 'AuditLogs', component: AuditLogs, meta: { title: '审计日志', roles: ['ADMIN'] } },
    ],
  },
  { path: '/:pathMatch(.*)*', redirect: '/' },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: () => ({ top: 0 }),
})

// ============ Navigation guards ============

router.beforeEach((to, _from, next) => {
  // Redirect to login if not authenticated
  if (to.meta.requiresAuth !== false && !getToken()) {
    return next({
      path: '/login',
      query: to.fullPath === '/' ? undefined : { redirect: to.fullPath },
    })
  }

  // Redirect to home if already logged in and going to login
  if (to.path === '/login' && getToken()) {
    return next('/')
  }

  const allowedRoles = to.meta.roles as string[] | undefined
  if (allowedRoles?.length) {
    try {
      const storedUser = localStorage.getItem('shoeodm_current_user')
      const role = storedUser ? JSON.parse(storedUser).role : null
      if (!role || !allowedRoles.includes(role)) {
        return next('/')
      }
    } catch {
      return next('/login')
    }
  }

  return next()
})

export default router
