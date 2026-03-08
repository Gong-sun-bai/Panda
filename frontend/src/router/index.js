import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  {
    path: '/login',
    name: 'Login',
    component: () => import('../views/Login.vue'),
    meta: { title: '登录' },
  },
  {
    path: '/',
    component: () => import('../views/Layout.vue'),
    redirect: '/dashboard',
    children: [
      {
        path: 'dashboard',
        name: 'Dashboard',
        component: () => import('../views/Dashboard.vue'),
        meta: { title: '仪表盘', icon: 'Odometer' },
      },
      {
        path: 'monitor',
        name: 'Monitor',
        component: () => import('../views/Monitor.vue'),
        meta: { title: '实时监控', icon: 'Monitor' },
      },
      {
        path: 'upload',
        name: 'VideoUpload',
        component: () => import('../views/VideoUpload.vue'),
        meta: { title: '视频检测', icon: 'VideoCamera' },
      },
      {
        path: 'analysis',
        name: 'Analysis',
        component: () => import('../views/Analysis.vue'),
        meta: { title: '数据分析', icon: 'DataAnalysis' },
      },
      {
        path: 'feed-supply',
        name: 'FeedSupply',
        component: () => import('../views/FeedSupply.vue'),
        meta: { title: '进料管理', icon: 'Box' },
      },
      {
        path: 'alerts',
        name: 'Alerts',
        component: () => import('../views/Alerts.vue'),
        meta: { title: '预警中心', icon: 'Bell' },
      },
    ],
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

// Guard: redirect to login if no token
router.beforeEach((to, from, next) => {
  const token = localStorage.getItem('panda_token')
  if (to.path !== '/login' && !token) {
    next('/login')
  } else {
    if (to.meta.title) {
      document.title = `${to.meta.title} - 🐼 熊猫食物检测系统`
    }
    next()
  }
})

export default router
