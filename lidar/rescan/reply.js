// Gives the database's answer back to whoever asked.
const answer = Array.isArray(msg.payload) && msg.payload[0] ? msg.payload[0].answer : undefined;
msg.headers = {'Content-Type': 'application/json', 'Cache-Control': 'no-store'};
msg.statusCode = answer === undefined ? 500 : answer.error ? 409 : 200;
msg.payload = answer === undefined ? {error: 'No answer from the database'} : answer;
return msg;
