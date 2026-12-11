// Two outputs: parameterized SQL, then rejection diagnostic. Sample counts are not parts.
try {
  const e = typeof msg.payload === 'string' ? JSON.parse(msg.payload) : msg.payload;
  if (!e || JSON.stringify(e).length > 100000) throw Error('Invalid event size');
  if (e.schema_version !== 'zebline.opcua.sample.v1' || e.simulated !== true) throw Error('Expected declared simulated OPC UA sample');
  const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
  if (!uuid.test(e.event_id) || !uuid.test(e.session_id)) throw Error('Invalid identity');
  for (const key of ['source_id','cell_id']) {
    if (typeof e[key] !== 'string' || !e[key].length || e[key].length > 128) throw Error('Invalid ' + key);
  }
  if (e.work_order != null && (typeof e.work_order !== 'string' || e.work_order.length > 128)) throw Error('Invalid work order');
  for (const key of ['source_timestamp','received_at']) {
    if (typeof e[key] !== 'string' || !/(Z|[+-]\d{2}:\d{2})$/.test(e[key]) || !Number.isFinite(Date.parse(e[key]))) throw Error('Invalid timestamp');
  }
  for (const key of ['sequence','good_count','reject_count','gap_before']) {
    if (!Number.isSafeInteger(e[key]) || e[key] < 0) throw Error('Invalid ' + key);
  }
  if (!Number.isSafeInteger(e.ideal_cycle_ms) || e.ideal_cycle_ms <= 0) throw Error('Invalid cycle time');
  if (!['RUN','DOWN'].includes(e.state) || typeof e.baseline !== 'boolean' || e.ua_status !== 'Good') throw Error('Invalid state or quality');
  msg.query = `WITH inserted AS (
    INSERT INTO opcua.telemetry_samples
      (event_id,source_id,session_id,sequence,source_timestamp,received_at,cell_id,work_order,state,good_count,reject_count,gap_before,baseline,event)
    VALUES ($1::uuid,$2,$3::uuid,$4,$5::timestamptz,$6::timestamptz,$7,$8,$9,$10,$11,$12,$13,$14::jsonb)
    ON CONFLICT (event_id) DO NOTHING RETURNING event_id
  ) SELECT event_id FROM inserted UNION ALL
    SELECT event_id FROM opcua.telemetry_samples WHERE event_id=$1::uuid AND event=$14::jsonb LIMIT 1`;
  msg.params = [e.event_id,e.source_id,e.session_id,e.sequence,e.source_timestamp,e.received_at,e.cell_id,e.work_order ?? null,e.state,e.good_count,e.reject_count,e.gap_before,e.baseline,JSON.stringify(e)];
  return [msg,null];
} catch (error) {
  return [null,{payload:{error:error.message}}];
}
