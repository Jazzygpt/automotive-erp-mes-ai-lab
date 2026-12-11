const fs=require('fs'),path=require('path'),assert=require('assert');
const base=path.join(__dirname,'../node-red');
const validate=new Function('msg',fs.readFileSync(path.join(base,'validate.js'),'utf8'));
const ack=new Function('msg','node',fs.readFileSync(path.join(base,'ack.js'),'utf8'));
const e={schema_version:'zebline.opcua.sample.v1',simulated:true,
 event_id:'b3b18007-9a40-46ab-87c8-cc10ae7b81c7',session_id:'a3b18007-9a40-46ab-87c8-cc10ae7b81c7',
 source_id:'cell01-opcua-sim',cell_id:'cell01',sequence:1,good_count:1,reject_count:0,gap_before:0,
 source_timestamp:'2026-12-09T22:00:00+00:00',received_at:'2026-12-09T22:00:01+00:00',
 state:'RUN',baseline:true,ua_status:'Good',ideal_cycle_ms:2000,work_order:"WO';DROP TABLE t;--"};
let count=0;
const check=(fn)=>{fn();count++;};
check(()=>{const [out,error]=validate({payload:JSON.stringify(e)});assert(!error);assert.equal(out.params[7],e.work_order);assert(!out.query.includes(e.work_order));});
check(()=>assert(validate({payload:{...e,simulated:false}})[1]));
check(()=>assert(validate({payload:{...e,good_count:-1}})[1]));
check(()=>assert(validate({payload:{...e,sequence:1.2}})[1]));
check(()=>assert(validate({payload:{...e,ua_status:'Bad'}})[1]));
check(()=>assert(validate({payload:{...e,source_timestamp:'2026-12-09T22:00:00'}})[1]));
check(()=>assert.equal(ack({payload:[]},{warn:()=>{}}),null));
check(()=>assert.deepEqual(JSON.parse(ack({payload:[{event_id:e.event_id}]},{}).payload),{event_id:e.event_id,stored:true}));
const flow=JSON.parse(fs.readFileSync(path.join(base,'opcua-to-mes.json'),'utf8'));
check(()=>assert.equal(flow.find(n=>n.id==='opcua-validate').func,fs.readFileSync(path.join(base,'validate.js'),'utf8')));
check(()=>assert.equal(flow.find(n=>n.id==='opcua-pg').split,false));
console.log(`${count} Node-RED function/flow checks passed; this is not a live PostgreSQL test.`);
