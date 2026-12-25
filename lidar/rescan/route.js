// Passes one action to its database function. Only these actions exist.
const actions = ['create', 'decide', 'claim', 'scanned', 'finish', 'list'];
const action = msg.req.params.action;
const reply = (code, text) => { msg.statusCode = code; msg.payload = {error: text}; return [null, msg]; };
if (!actions.includes(action)) return reply(404, 'No such action');
// Requiring JSON stops another website from pressing Approve through the browser.
if (!/^application\/json/i.test(msg.req.headers['content-type'] || '')) return reply(415, 'Send JSON');
if (!msg.payload || typeof msg.payload !== 'object' || Array.isArray(msg.payload)) return reply(400, 'Send a JSON object');
const text = JSON.stringify(msg.payload);
if (text.length > 50000) return reply(413, 'Too large');
msg.query = `SELECT lidar.rescan_${action}($1::jsonb) AS answer`;
msg.params = [text];
return [msg, null];
