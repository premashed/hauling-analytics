import { createRouter, createWebHistory } from 'vue-router'
import { isAuthenticated } from './services/auth'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/login',
      name: 'login',
      component: () => import('./views/LoginView.vue'),
      meta: { public: true },
    },
    {
      path: '/',
      name: 'dashboard',
      component: () => import('./views/DashboardView.vue'),
    },
    {
      path: '/trips',
      name: 'trips',
      component: () => import('./views/TripsView.vue'),
    },
    {
      path: '/drivers',
      name: 'drivers',
      component: () => import('./views/DriversView.vue'),
    },
    {
      path: '/vehicles',
      name: 'vehicles',
      component: () => import('./views/VehiclesView.vue'),
    },
    {
      path: '/indicators',
      name: 'indicators',
      component: () => import('./views/IndicatorsView.vue'),
    },
    {
      path: '/analysis',
      name: 'analysis',
      component: () => import('./views/AnalysisView.vue'),
    },
  ],
})

// Navigation guard: защита роутов
router.beforeEach((to, _from, next) => {
  const isPublic = to.meta.public === true

  if (!isPublic && !isAuthenticated()) {
    // Сохраняем URL для редиректа после логина
    next({ name: 'login', query: { redirect: to.fullPath } })
  } else if (to.name === 'login' && isAuthenticated()) {
    // Если уже залогинен — редирект на главную
    next({ name: 'dashboard' })
  } else {
    next()
  }
})

export default router
