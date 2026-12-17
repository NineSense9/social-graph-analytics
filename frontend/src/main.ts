import { createApp } from 'vue'
import ElementPlus from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import 'element-plus/dist/index.css'
import 'element-plus/theme-chalk/dark/css-vars.css'
import 'misans/lib/Normal/MiSansVF.min.css'
import '@/styles/tokens.css'
import '@/styles/base.css'
import '@/styles/element-overrides.css'

import App from './App.vue'
import router from './router'
import { initTheme } from '@/stores/theme'

initTheme()

const app = createApp(App)
app.use(router)
app.use(ElementPlus, { locale: zhCn })
app.mount('#app')
