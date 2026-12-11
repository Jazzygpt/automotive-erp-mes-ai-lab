const fs = require('fs');
const assert = require('assert');
const path = require('path');
const dir = path.join(__dirname, './node-red');
const validate = new Function('msg', fs.readFileSync(path.join(dir,'validate.js'),'utf8'));
const ack = new Function('msg','node',fs.readFileSync(path.join(dir,'ack.js'),'utf8'));
const event = {
 schema_version:'1.0',simulated:false,inspection_id:'bccb3ddc-5d54-4a67-94af-9349955fbd92',
 captured_at:'2026-12-08T21:43:00+00:00', inspected_at:'2026-12-08T21:43:01+00:00',
 cell_id:'cell01', camera_id:'droidcam-01',model:'yolo11n.pt',model_version:'test-stub',
 expected_class:'bottle',rule:'object_presence_v1',weights_sha256:'a'.repeat(64),image_sha256:'b'.repeat(64),
 inference_ms:10,confidence_threshold:0.5,detections:[],outcome:'NOT_DETECTED',work_order:"WO'; DROP TABLE t; --"
};
let result = validate({payload: JSON.stringify(event)});
assert.equal(result[1], null);
assert.equal(result[0].params[5],event.work_order);
assert(!result[0].query.includes(event.work_order));
assert(validate({payload: {...event, simulated:true}})[1]);
assert(validate({payload: {...event, outcome:'DETECTED'}})[1]);
assert(validate({payload:'broken json'})[1]);
assert(validate({payload:{...event,captured_at:'2026-12-08T21:43:00'}})[1]);
assert.equal(ack({payload:[]},{warn:()=>{}}),null);
assert.deepEqual(JSON.parse(ack({payload:[{inspection_id:event.inspection_id}]},{}).payload),{inspection_id:event.inspection_id,stored:true});
console.log('7 Node-RED validation/ack checks passed (function execution, not a live Node-RED/DB test).');
