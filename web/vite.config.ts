import { createLogger, defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Search words are patient names, and a failed proxy request is logged with its address.
const logger = createLogger()
const logError = logger.error
// The class ends at the colour code that follows the address.
// eslint-disable-next-line no-control-regex
logger.error = (message, options) => logError(message.replace(/\?[^\s\u001b]*/g, ''), options)

export default defineConfig({
  customLogger: logger,
  plugins: [react()],
  server: {
    port: 3000,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
    },
  },
})
