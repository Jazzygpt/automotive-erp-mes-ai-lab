import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react()],
  server: { proxy: { '/api': 'http://127.0.0.1:8090' } },
  // The database tests share one database, so test files run one at a time.
  test: { include: ['test/**/*.test.ts'], fileParallelism: false },
})
