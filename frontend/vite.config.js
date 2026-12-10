
import { existsSync } from 'node:fs'
import path from 'node:path'
import { spawn } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

const frontendDir = path.dirname(fileURLToPath(import.meta.url))
const backendDir = path.resolve(frontendDir, '../backend')
const backendPython = path.join(backendDir, '.venv', 'Scripts', 'python.exe')

function localBackend() {
  return {
    name: 'codemonk-local-backend',
    configureServer(server) {
      if (process.env.CODEMONK_AUTO_BACKEND === 'false' || !existsSync(backendPython)) {
        return
      }

      const backend = spawn(
        backendPython,
        ['-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8000'],
        { cwd: backendDir, stdio: 'inherit', windowsHide: true },
      )
      backend.on('error', (error) => {
        server.config.logger.error(`Could not start the local backend: ${error.message}`)
      })
      server.httpServer?.once('close', () => backend.kill())
    },
  }
}

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    localBackend(),
  ],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true
      }
    }
  }
})
