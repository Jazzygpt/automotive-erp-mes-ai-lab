import type { SupplierOrder } from '../shared/types.ts'
import type { Db } from './db.ts'

/** Supplier orders that are not fully delivered, latest first. */
export async function supplierOrders(db: Db): Promise<SupplierOrder[]> {
  const { rows } = await db.query<SupplierOrder>(
    `SELECT po_number AS po, supplier, item, work_order_id AS "orderId", qty_ordered AS ordered, qty_received AS received,
            qty_ordered - qty_received AS missing, due_date AS due, greatest(current_date - due_date, 0) AS "daysLate"
     FROM helpdesk.supplier_orders WHERE qty_received < qty_ordered ORDER BY due_date`)
  return rows
}
