# Continue the camera -> MES connection

Confirmed on the laptop: PostgreSQL connector installed, Node-RED restarted, and `vision.inspection_results` migration completed. Camera-to-MES acknowledgement is still unverified.

1. Open <http://localhost:1880>, then Menu -> Import -> select file.
2. Import `C:\Dev\zebline-local-vision\node-red\inspection-flow.json` once.
3. Edit the imported MQTT broker: host `automotive-assembly-lab-mosquitto-1`, port `1883`, existing credentials if required.
4. Edit the PostgreSQL connection: host `automotive-assembly-lab-postgres-1`, port `5432`, database `manufacturing`, local database credentials. Keep Split results disabled and query blank.
5. Deploy Modified Flows. Check the Debug panel.
6. Edit the camera app's parent `.env` at `C:\Dev\zebline-local-vision\.env`: `MQTT_ENABLED=true`, `MQTT_HOST=localhost`, `MQTT_PORT=1883`. Preserve camera URL and credentials. Keep `AUTO_RECORD=false` for this test.
7. Set an intended existing `WORK_ORDER` reference if you want the next inspection associated with it. Previously saved events retain their original references; the app does not rewrite their history.
8. Restart `START_LOCAL.cmd`, point the camera at a recognisable object, and press **S**. Pending older saved inspections may also be delivered.
9. Wait for **MES confirmed** to increase and for Node-RED to show a matching stored acknowledgement.

Check rows using one PowerShell line:

```powershell
docker exec automotive-assembly-lab-postgres-1 psql -U factory -d manufacturing -c "SELECT inspection_id, captured_at, work_order, outcome FROM vision.inspection_results ORDER BY stored_at DESC LIMIT 5;"
```

`DETECTED`/`NOT_DETECTED` are object-presence results, not validated pass/fail quality judgments. Vision inspections and OPC UA telemetry use separate MQTT topics and tables. Neither addition changes ERP stock or production counts automatically.
