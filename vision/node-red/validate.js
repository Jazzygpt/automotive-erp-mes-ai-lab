// Function node: two outputs, valid SQL request and rejected-event diagnostic.
try {
    const e = typeof msg.payload === 'string' ? JSON.parse(msg.payload) : msg.payload;
    if (!e || JSON.stringify(e).length > 100000) throw Error('Invalid event size');
    if (e.schema_version !== '1.0' || e.simulated !== false) throw Error('Expected real v1 inspection');
    if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(e.inspection_id)) throw Error('Invalid inspection ID');
    for (const k of ['captured_at','inspected_at']) {
        if (typeof e[k] !== 'string' || !/(Z|[+-]\d{2}:\d{2})$/.test(e[k]) || !Number.isFinite(Date.parse(e[k]))) throw Error('Invalid timestamp');
    }
    for (const k of ['cell_id','camera_id','model','model_version','expected_class','rule']) {
        if (typeof e[k] !== 'string' || !e[k].length || e[k].length > 128) throw Error('Invalid ' + k);
    }
    for (const k of ['work_order','part_serial']) {
        if (e[k] != null && (typeof e[k] !== 'string' || e[k].length > 128)) throw Error('Invalid ' + k);
    }
    for (const k of ['weights_sha256','image_sha256']) {
        if (!/^[0-9a-f]{64}$/.test(e[k])) throw Error('Invalid hash');
    }
    if (!Number.isFinite(e.inference_ms) || e.inference_ms < 0) throw Error('Invalid timing');
    if (!Number.isFinite(e.confidence_threshold) || e.confidence_threshold < 0.05 || e.confidence_threshold > 1) throw Error('Invalid threshold');
    if (!Array.isArray(e.detections) || e.detections.length > 100) throw Error('Invalid detections');
    for (const d of e.detections) {
        if (typeof d.label !== 'string' || !Number.isInteger(d.class_id) || d.class_id < 0 ||
            !Number.isFinite(d.confidence) || d.confidence < 0 || d.confidence > 1 ||
            !Array.isArray(d.bbox_xyxy) || d.bbox_xyxy.length !== 4 || !d.bbox_xyxy.every(Number.isFinite)) throw Error('Invalid detection');
    }
    const found = e.detections.some(d => d.label === e.expected_class && d.confidence >= e.confidence_threshold);
    if (e.outcome !== (found ? 'DETECTED' : 'NOT_DETECTED')) throw Error('Outcome mismatch');
    msg.query = `WITH inserted AS (
      INSERT INTO vision.inspection_results
      (inspection_id,captured_at,inspected_at,cell_id,camera_id,work_order,part_serial,outcome,event)
      VALUES ($1::uuid,$2::timestamptz,$3::timestamptz,$4,$5,$6,$7,$8,$9::jsonb)
      ON CONFLICT (inspection_id) DO NOTHING RETURNING inspection_id
    ) SELECT inspection_id FROM inserted
      UNION ALL SELECT inspection_id FROM vision.inspection_results
      WHERE inspection_id=$1::uuid AND event=$9::jsonb LIMIT 1`;
    msg.params = [e.inspection_id,e.captured_at,e.inspected_at,e.cell_id,e.camera_id,
                  e.work_order ?? null,e.part_serial ?? null,e.outcome,JSON.stringify(e)];
    return [msg, null];
} catch (err) {
    return [null, {payload: {error: err.message}}];
}
