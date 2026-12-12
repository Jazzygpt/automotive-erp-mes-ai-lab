// PostgreSQL output must be a full result array: disable Split results.
if (!Array.isArray(msg.payload) || !msg.payload[0]?.event_id) {
  node.warn('No matching committed OPC UA row; event stays queued');
  return null;
}
return {payload:JSON.stringify({event_id:msg.payload[0].event_id,stored:true})};
