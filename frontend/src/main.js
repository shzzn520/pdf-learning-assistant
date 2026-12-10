import { createSSRApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import './styles/index.scss'
// 管理后台设计层：仅 .adm-* 前缀类，对用户端页面无任何视觉影响
import './styles/admin.scss'

export function createApp() {
  const app = createSSRApp(App)
  app.use(createPinia())
  return { app }
}
