// Execute the migration and actual Node-RED SQL with embedded PostgreSQL (PGlite).
// This tests SQL semantics, not the user's Docker PostgreSQL server or Node-RED runtime.
const fs=require('fs'),path=require('path'),assert=require('assert');
const {PGlite}=require(process.env.PGLITE_MODULE || '@electric-sql/pglite');
const root=path.join(__dirname,'..');
const validate=new Function('msg',fs.readFileSync(path.join(root,'node-red/validate.js'),'utf8'));
const e={schema_version:'zebline.opcua.sample.v1',simulated:true,
 event_id:'b3b18007-9a40-46ab-87c8-cc10ae7b81c7',session_id:'a3b18007-9a40-46ab-87c8-cc10ae7b81c7',
 source_id:'test-cell',cell_id:'cell01',sequence:1,good_count:1,reject_count:0,gap_before:0,
 source_timestamp:'2026-12-09T22:00:00+00:00',received_at:'2026-12-09T22:00:01+00:00',
 state:'RUN',baseline:true,ua_status:'Good',ideal_cycle_ms:2000,work_order:'MFG-WO-TEST'};
async function main(){
 const db=new PGlite();
 try{
  const migration=fs.readFileSync(path.join(root,'sql/002_opcua_telemetry.sql'),'utf8');
  await db.exec(migration); await db.exec(migration);
  const [message,error]=validate({payload:e}); assert(!error);
  let first=await db.query(message.query,message.params); assert.equal(first.rows[0].event_id,e.event_id);
  let second=await db.query(message.query,message.params); assert.equal(second.rows[0].event_id,e.event_id);
  assert.equal((await db.query('SELECT count(*)::int AS n FROM opcua.telemetry_samples')).rows[0].n,1);
  const [collision]=validate({payload:{...e,good_count:9}});
  assert.equal((await db.query(collision.query,collision.params)).rows.length,0);
  assert.equal((await db.query('SELECT good_count::int FROM opcua.telemetry_samples')).rows[0].good_count,1);
  const [otherID]=validate({payload:{...e,event_id:'c3b18007-9a40-46ab-87c8-cc10ae7b81c7'}});
  await assert.rejects(db.query(otherID.query,otherID.params));
  await db.exec(fs.readFileSync(path.join(root,'sql/verify.sql'),'utf8'));
  console.log('6 SQL scenarios passed: repeat migration, insert, replay, one-row identity, conflicting payload, alternate-ID constraint; verification queries executed.');
 }finally{await db.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1});
