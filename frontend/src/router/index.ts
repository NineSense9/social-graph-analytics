import { createRouter, createWebHashHistory } from 'vue-router'

const router = createRouter({
  history: createWebHashHistory(),
  scrollBehavior(_to, _from, saved) {
    return saved ?? { top: 0 }
  },
  routes: [
    {
      path: '/',
      name: 'Home',
      component: () => import('@/views/HomeView.vue'),
      meta: { title: '总览', immersive: true },
    },
    {
      path: '/circle',
      name: 'Circle',
      component: () => import('@/views/CircleView.vue'),
      meta: { title: '社交圈' },
    },
    {
      path: '/query',
      name: 'Query',
      component: () => import('@/views/QueryView.vue'),
      meta: { title: '关系查询' },
    },
    {
      path: '/anomaly',
      name: 'Anomaly',
      component: () => import('@/views/AnomalyView.vue'),
      meta: { title: '异常检测' },
    },
    {
      path: '/data',
      name: 'Data',
      component: () => import('@/views/DataView.vue'),
      meta: { title: '数据管理' },
    },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})

router.afterEach((to) => {
  document.title = `${(to.meta.title as string) || '总览'} · 社交图谱分析`
})

export default router
