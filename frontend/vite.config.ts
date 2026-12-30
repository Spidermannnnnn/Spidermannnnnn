import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { resolve } from 'path'

export default defineConfig(() => {
  // 后端默认 8000；如果 8000 被别的进程占着，用 API_PROXY_TARGET 指定实际端口
  const apiTarget = process.env.API_PROXY_TARGET || 'http://127.0.0.1:8100'
  const wsTarget = apiTarget.replace(/^http/, 'ws')

  return {
    plugins: [vue()],
    resolve: {
      alias: {
        '@': resolve(__dirname, 'src')
      }
    },
    server: {
    hmr: { overlay: false, host: '127.0.0.1', clientPort: 5173 },
      // 默认绑 127.0.0.1：Vite 用 localhost 时会优先解析成 ::1，只监听 IPv6，
      // 导致 http://127.0.0.1:5173 连不上。需要局域网访问时用 WEB_HOST=0.0.0.0。
      host: process.env.WEB_HOST || '127.0.0.1',
      port: 5173,
      proxy: {
        '/api/live': { target: wsTarget, ws: true, changeOrigin: true },
        '/api/avatar': { target: wsTarget, ws: true, changeOrigin: true },
'/api': {
          target: apiTarget,
          changeOrigin: true,
        },
        '/ws': {
          target: wsTarget,
          ws: true,
          changeOrigin: true
        },
        // 后端 SSE（任务进度、租户通知）：前端用相对路径请求，避免硬编码后端端口
        '/sse': {
          target: apiTarget,
          changeOrigin: true
        },
        '/task/stream': {
          target: apiTarget,
          changeOrigin: true
        },
        // MinIO 桶里的素材/成片：后端返回的是 /storage/<bucket>/<key>，
        // 生产由 nginx 反代，开发态需要 Vite 转发到 MinIO（默认 http://127.0.0.1:9000）
        '/storage': {
          target: process.env.MINIO_PROXY_TARGET || 'http://127.0.0.1:9000',
          changeOrigin: true,
          rewrite: (path) => path.replace(/^\/storage/, '')
        }
      }
    }
  }
})


