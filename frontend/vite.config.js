import { defineConfig } from 'vite'
import uni from '@dcloudio/vite-plugin-uni'

// uni-app Vue3 标准 Vite 配置：没有它 npm run dev:mp-weixin 无法编译
export default defineConfig({
  plugins: [uni()]
})
