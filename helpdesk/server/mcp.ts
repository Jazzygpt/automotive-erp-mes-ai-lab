// Lets Claude Desktop write drafts at no extra cost. It has no database sign-in and no approve tool.
import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js'
import { StdioServerTransport } from '@modelcontextprotocol/sdk/server/stdio.js'
import { z } from 'zod'

const base = process.env.HELPDESK_URL ?? 'http://127.0.0.1:8090'

async function call(path: string, body?: unknown) {
  const response = await fetch(base + path, body === undefined ? {} : { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) })
  const text = await response.text()
  return { content: [{ type: 'text' as const, text }], isError: !response.ok }
}

const server = new McpServer({ name: 'factory-helpdesk', version: '1.0.0' })
const rules = 'Use only these facts. Do not add a cause, date or promise that is not in them.'

server.registerTool('order_status', { description: 'Read the live status and problems of every work order.' }, () => call('/api/orders'))
server.registerTool('late_supplier_orders', { description: 'List supplier orders that are not fully delivered.' }, () => call('/api/supplier-orders'))
server.registerTool('shift_handover_facts', { description: `Collect the facts for a shift handover. ${rules}` }, () => call('/api/fact-packs', { kind: 'HANDOVER' }))
server.registerTool('supplier_followup_facts', { description: `Collect the facts for a message to one supplier. ${rules}`, inputSchema: { po: z.string() } }, ({ po }) => call('/api/fact-packs', { kind: 'SUPPLIER', po }))
server.registerTool('save_draft', {
  description: 'Save a draft for a person to check. It is refused if it contains a number that is not in the facts. Nothing is sent.',
  inputSchema: { factPackId: z.string(), body: z.string() },
}, (draft) => call('/api/drafts', draft))

await server.connect(new StdioServerTransport())
