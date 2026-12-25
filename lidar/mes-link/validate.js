// Output 1: safe insert for the database. Output 2: why a result was refused.
try {
  const text = typeof msg.payload === 'string' ? msg.payload : JSON.stringify(msg.payload);
  if (text.length > 200000) throw Error('Too large');
  const e = JSON.parse(text);
  const need = (ok, what) => { if (!ok) throw Error('Invalid ' + what); };
  const isText = v => typeof v === 'string' && v.length > 0 && v.length <= 128;
  const isShare = v => typeof v === 'number' && v >= 0 && v <= 1;
  need(e && e.schema_version === 'zebline.lidar.scan.v1', 'schema');
  need(/^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(e.event_id), 'event ID');
  for (const key of ['source_id', 'scan_id', 'cell_id']) need(isText(e[key]), key);
  need(isText(e.scanned_at) && /(Z|[+-]\d{2}:\d{2})$/.test(e.scanned_at)
       && Number.isFinite(Date.parse(e.scanned_at)), 'time');
  need(typeof e.simulated === 'boolean', 'simulated flag');
  need(Array.isArray(e.slots) && e.slots.length >= 1 && e.slots.length <= 500, 'slots');
  for (const s of e.slots) {
    need(s && isText(s.id) && isShare(s.hidden) && Number.isSafeInteger(s.dots) && s.dots >= 0, 'slot');
    need(s.state === 'OCCUPIED' ? s.fill === null || isShare(s.fill)
       : s.state === 'EMPTY' ? s.fill === 0
       : s.state === 'UNKNOWN' && s.fill === null, 'slot state');
  }
  // One statement, so a scan and all its slots are stored together or not at all.
  // It returns the ID only if this exact scan is now in the table.
  msg.query = `WITH new_scan AS (
      INSERT INTO lidar.scans (event_id, source_id, scan_id, cell_id, scanned_at, simulated, event)
      VALUES ($1::uuid, $2, $3, $4, $5::timestamptz, $6::boolean, $7::jsonb)
      ON CONFLICT DO NOTHING RETURNING event_id, event
    ), new_slots AS (
      INSERT INTO lidar.slot_observations (event_id, slot_id, state, fill_level, hidden, dots)
      SELECT n.event_id, s.id, s.state, s.fill, s.hidden, s.dots
      FROM new_scan n CROSS JOIN LATERAL jsonb_to_recordset(n.event->'slots')
        AS s(id text, state text, fill float8, hidden float8, dots int)
    )
    SELECT event_id FROM new_scan
    UNION ALL
    SELECT event_id FROM lidar.scans WHERE event_id = $1::uuid AND event = $7::jsonb
    LIMIT 1`;
  msg.params = [e.event_id, e.source_id, e.scan_id, e.cell_id, e.scanned_at, e.simulated, text];
  return [msg, null];
} catch (error) {
  return [null, {payload: {error: error.message}}];
}
