import { expect, test } from 'vitest'
import type { Order } from '../shared/types.ts'
import { unknownNumbers } from '../server/drafts.ts'
import { judge, type OrderFacts } from '../server/orders.ts'
import { findOrder, keyWords, similarity } from '../server/questions.ts'

const facts: OrderFacts = {
  id: 'WO-1', product: 'Bracket', machine: 'PRESS-01', dbStatus: 'IN_PROGRESS', target: 1000, good: 500, rejected: 5, postedToErp: 500,
  machineStatus: 'RUNNING', minutesSinceSignal: 1, partsPerHour: 100, lateMaterial: [],
}
const codes = (change: Partial<OrderFacts>) => judge({ ...facts, ...change }).problems.map((p) => p.code)

test('a healthy order has no problems and a finish estimate', () => {
  const order = judge(facts)
  expect(order.problems).toEqual([])
  expect(order.hoursLeft).toBe(5)
})
test('each problem is reported', () => {
  expect(codes({ machineStatus: 'STOPPED' })).toEqual(['MACHINE_STOPPED'])
  expect(codes({ rejected: 60 })).toEqual(['HIGH_REJECTS'])
  expect(codes({ postedToErp: 20 })).toEqual(['ERP_BEHIND'])
  expect(codes({ good: 1200, rejected: 0, postedToErp: 1200 })).toEqual(['OVER_TARGET'])
  expect(codes({ lateMaterial: [{ po: 'PO-1', item: 'nut', missing: 3, daysLate: 1 }] })).toEqual(['MATERIAL_LATE'])
})
test('an old signal is never shown as a running machine', () => {
  const order = judge({ ...facts, minutesSinceSignal: 60 })
  expect(order.problems.map((p) => p.code)).toEqual(['NO_SIGNAL'])
  expect(order.hoursLeft).toBeNull()
  expect(judge({ ...facts, machineStatus: null, minutesSinceSignal: null }).problems[0]?.code).toBe('NO_SIGNAL')
})
test('a finished order is not marked as stopped', () => {
  expect(codes({ dbStatus: 'COMPLETED', machineStatus: null, minutesSinceSignal: null, good: 1000, postedToErp: 1000 })).toEqual([])
})
test('numbers that are not in the facts are found', () => {
  const pack = { po: 'PO-501', missing: 1300, due: '2026-12-21' }
  expect(unknownNumbers('PO-501: 1,300 missing, due 2026-12-21', pack)).toEqual([])
  expect(unknownNumbers('PO-501: 1,300 missing, 250 arriving', pack)).toEqual([250])
})
test('an order is found by its last digits, but never guessed', () => {
  const orders = ['A-WO-101', 'B-WO-101', 'A-WO-102'].map((id) => ({ id }) as Order)
  expect(findOrder('where is 102', orders)?.id).toBe('A-WO-102')
  expect(findOrder('where is 101', orders)).toBeUndefined()
  expect(findOrder('where is b-wo-101', orders)?.id).toBe('B-WO-101')
})
test('questions with the same meaning words are grouped', () => {
  expect(similarity(keyWords('How do I record scrap?'), keyWords('where to record my scrap'))).toBe(1)
  expect(similarity(keyWords('How do I record scrap?'), keyWords('Where is the first aid box'))).toBe(0)
})
