// Only a completed database query with a matching row may acknowledge storage.
if (!Array.isArray(msg.payload) || !msg.payload[0]?.inspection_id) {
    node.warn('No matching stored row; inspection remains queued on relay');
    return null;
}
return {payload: JSON.stringify({inspection_id: msg.payload[0].inspection_id, stored: true})};
