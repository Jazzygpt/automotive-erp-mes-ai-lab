// The database refused or could not be reached.
node.warn(msg.error.message);
msg.headers = {'Content-Type': 'application/json'};
msg.statusCode = 503;
msg.payload = {error: 'MES database: ' + msg.error.message};
return msg;
