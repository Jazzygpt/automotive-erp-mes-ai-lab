import { Client } from '@modelcontextprotocol/sdk/client/index.js'
import { StdioClientTransport } from '@modelcontextprotocol/sdk/client/stdio.js'
import { expect, test } from 'vitest'
import { buildApp } from '../server/app.ts'
import { freshDb } from './setup-db.ts'

test('Claude can collect facts and save a draft, but cannot approve one', async () => {
  const db = await freshDb()
  const app = buildApp(db)
  const url = await app.listen({ host: '127.0.0.1', port: 0 })
  const client = new Client({ name: 'test', version: '1' })
  await client.connect(new StdioClientTransport({ command: process.execPath, args: ['server/mcp.ts'], env: { HELPDESK_URL: url } }))
  try {
    const { tools } = await client.listTools()
    expect(tools.map((t) => t.name).sort()).toEqual(['late_supplier_orders', 'order_status', 'save_draft', 'shift_handover_facts', 'supplier_followup_facts'])
    const reply = (await client.callTool({ name: 'supplier_followup_facts', arguments: { po: 'SAMPLE-PO-501' } })).content as { text: string }[]
    const pack = JSON.parse(reply[0]!.text)
    expect((await client.callTool({ name: 'save_draft', arguments: { factPackId: pack.id, body: 'Send 777 now' } })).isError).toBe(true)
    expect((await client.callTool({ name: 'save_draft', arguments: { factPackId: pack.id, body: '300 blanks are late' } })).isError).toBeFalsy()
  } finally {
    await client.close(); await app.close(); await db.end()
  }
})
