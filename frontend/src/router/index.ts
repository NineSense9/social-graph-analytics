import { createRouter, createWebHashHistory } from 'vue-router'
import WorkbenchView from '@/views/WorkbenchView.vue'
import DataManageView from '@/views/DataManageView.vue'
import AnomalyEvalView from '@/views/AnomalyEvalView.vue'

const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    {
      path: '/',
      redirect: '/workbench',
    },
    {
      path: '/workbench',
      name: 'Workbench',
      component: WorkbenchView,
      meta: { title: '社交图谱与关系查询工作台' },
    },
    {
      path: '/data',
      name: 'DataManage',
      component: DataManageView,
      meta: { title: '图数据导入与节点关系管理' },
    },
    {
      path: '/anomaly',
      name: 'AnomalyEval',
      component: AnomalyEvalView,
      meta: { title: '异常节点检测对比与评估' },
    },
  ],
})

export default router
