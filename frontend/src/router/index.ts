import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import EiaAcceptanceView from '@/views/EiaAcceptanceView.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    // 环评代核有固定路径，必须排在动态模块路由之前。
    { path: '/eia_acceptance', name: 'eia_acceptance', component: EiaAcceptanceView },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
