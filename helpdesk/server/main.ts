import { buildApp } from './app.ts'
import { connect } from './db.ts'

const url = process.env.DATABASE_URL
if (!url) throw new Error('Set DATABASE_URL')
const db = connect(url)
const app = buildApp(db, true)
await app.listen({ host: process.env.HOST ?? '127.0.0.1', port: Number(process.env.PORT ?? 8090) })
for (const signal of ['SIGINT', 'SIGTERM'] as const)
  process.once(signal, async () => { await app.close(); await db.end(); process.exit(0) })
