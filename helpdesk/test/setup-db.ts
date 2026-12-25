import { connect, type Db } from '../server/db.ts'
import { setup } from '../server/setup.ts'

/** Loads fresh sample data and signs in as the restricted app role. OWNER_DATABASE_URL must be a throwaway test database. */
export async function freshDb(): Promise<Db> {
  const owner = process.env.OWNER_DATABASE_URL
  if (!owner) throw new Error('Set OWNER_DATABASE_URL to a test database that has database/schema.sql loaded')
  await setup(owner, 'test-only', true)
  const url = new URL(owner)
  url.username = 'helpdesk_app'
  url.password = 'test-only'
  return connect(url.href)
}
