// Demo only: adds one reading a minute per sample machine, so the demo stays live. Never used with a real MES.
import pg from 'pg'

const db = new pg.Client({ connectionString: process.env.OWNER_DATABASE_URL })
await db.connect()
const step = () => db.query(
  `INSERT INTO machine_samples (machine_id, sample_time, machine_status, produced, good_parts, rejected, temperature_c, cycle_time_s, vibration_mm_s, source_protocol)
   SELECT machine_id, now(), machine_status, produced + made, good_parts + made, rejected, temperature_c, cycle_time_s, vibration_mm_s, 'SAMPLE'
   FROM (SELECT DISTINCT ON (machine_id) *, CASE WHEN machine_status <> 'RUNNING' THEN 0 WHEN machine_id = 'PRESS-01' THEN 1 ELSE (random() < 0.4)::int END AS made
         FROM machine_samples WHERE source_protocol = 'SAMPLE' ORDER BY machine_id, sample_time DESC) latest`)
setInterval(() => step().catch((e) => { console.error(e); process.exit(1) }), 60_000)
process.once('SIGTERM', () => process.exit(0))
console.log('Simulating the sample machines')
