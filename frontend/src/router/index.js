import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const routes = [
  {
    path: '/login',
    name: 'Login',
    component: () => import('@/views/auth/Login.vue'),
    meta: { guest: true }
  },
  {
    path: '/register',
    name: 'Register',
    component: () => import('@/views/auth/Register.vue'),
    meta: { guest: true }
  },
  {
    path: '/',
    component: () => import('@/views/Layout.vue'),
    meta: { requiresAuth: true },
    children: [
      {
        path: '',
        redirect: '/market'
      },
      {
        path: 'market',
        name: 'Market',
        component: () => import('@/views/market/MarketList.vue'),
        meta: { title: '行情中心' }
      },
      {
        path: 'stock/:id',
        name: 'StockDetail',
        component: () => import('@/views/market/StockDetail.vue'),
        meta: { title: '股票详情' }
      },
      {
        path: 'trade',
        name: 'Trade',
        component: () => import('@/views/trade/TradePanel.vue'),
        meta: { title: '交易' }
      },
      {
        path: 'positions',
        name: 'Positions',
        component: () => import('@/views/position/PositionList.vue'),
        meta: { title: '持仓' }
      },
      {
        path: 'assets',
        name: 'Assets',
        component: () => import('@/views/asset/AssetOverview.vue'),
        meta: { title: '资产' }
      },
      {
        path: 'orders',
        name: 'Orders',
        component: () => import('@/views/trade/OrderHistory.vue'),
        meta: { title: '交易记录' }
      },
      {
        path: 'admin/users',
        name: 'AdminUsers',
        component: () => import('@/views/admin/UserList.vue'),
        meta: { title: '用户管理', admin: true }
      },
      {
        path: 'admin/trades',
        name: 'AdminTrades',
        component: () => import('@/views/admin/AllTrades.vue'),
        meta: { title: '全市场流水', admin: true }
      },
      {
        path: 'admin/config',
        name: 'AdminConfig',
        component: () => import('@/views/admin/SystemConfig.vue'),
        meta: { title: '系统配置', admin: true }
      }
    ]
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

let appReady = false

router.beforeEach(async (to, from, next) => {
  if (!appReady) {
    const authStore = useAuthStore()
    if (authStore.token) {
      await authStore.fetchMe()
    }
    appReady = true
  }

  const authStore = useAuthStore()

  if (to.meta.requiresAuth && !authStore.token) {
    next({ name: 'Login', query: { redirect: to.fullPath } })
  } else if (to.meta.guest && authStore.token) {
    next({ path: '/' })
  } else if (to.meta.admin && authStore.user?.role !== 'admin') {
    next({ path: '/' })
  } else {
    next()
  }
})

export default router
