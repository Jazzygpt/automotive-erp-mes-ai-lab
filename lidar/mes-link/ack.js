// Sign for the scan only when the database says it is stored.
if (!Array.isArray(msg.payload) || !msg.payload[0]?.event_id) {
  node.warn('No matching stored scan, so no signature. The edge agent keeps it and retries.');
  return null;
}
return {payload: JSON.stringify({event_id: msg.payload[0].event_id, stored: true})};
