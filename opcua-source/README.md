# OPC UA source alongside the existing MQTT/MES lab

**Purpose:** demonstrate PLC-style telemetry entering MES, with work-order evidence readable alongside ERPNext. The source simulates an assembly cell; the OPC UA client/server and MQTT transport are real protocol implementations. No robot or physical PLC is claimed.

This is an additive module. Your existing Modbus virtual PLC, gateway, telemetry writer, MES API, ERPNext and camera app keep their existing responsibilities.

## Data path

```mermaid
flowchart TD
    S["Simulated cell / OPC UA server"] -->|"Read-only subscription"| C["Collector + SQLite outbox"]
    C -->|"MQTT QoS 1"| B["Existing Mosquitto"]
    B --> N["Node-RED validation"]
    N -->|"Parameterized insert"| M["PostgreSQL MES / opcua schema"]
    M -.->|"Committed-row acknowledgement via MQTT"| C
    M --> R["Read-only work-order report"]
    E["ERPNext work order"] -->|"GET only"| R
```

The acknowledgement is generated after the database query returns a matching stored row. A broker PUBACK alone never marks a sample as MES-confirmed.

## 1. Configure the addition

Use PowerShell. Run each command individually, in order.

```powershell
Set-Location C:\Dev\zebline-local-vision\opcua-source
```

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

```powershell
notepad .env
```

Defaults match the services confirmed on your laptop:

| Setting | Value |
|---|---|
| Docker network | `automotive-assembly-lab_default` |
| MQTT from the collector container | `automotive-assembly-lab-mosquitto-1:1883` |
| MQTT results | `factory/lab/cell01/opcua/result` |
| MES acknowledgements | `factory/lab/cell01/opcua/ack` |
| OPC UA on Windows | `opc.tcp://localhost:4841/zebline/` |
| Source inside Docker | `opc.tcp://opcua-source:4840/zebline/` |
| Sample interval | 2 seconds |
| Work order | Blank until you set an actual reference |

Set MQTT credentials only if your existing broker requires them. Set `WORK_ORDER` to an existing lab order, for example `MFG-WO-2026-00003`, only if that is the order you intend to demonstrate. A reference does not verify that the source produced those ERP units.

Leave the optional `PG*` and `ERP_*` report settings blank until section 6. No credentials belong in Git. Do not use the camera app's parent `.env` for this module.

## 2. Add the MES telemetry table

Your existing database is **manufacturing** and the setup account is **factory**. This migration creates only `opcua.telemetry_samples`; it does not add to production quantities or alter the vision table.

```powershell
Get-Content -Raw "C:\Dev\zebline-local-vision\opcua-source\sql\002_opcua_telemetry.sql" | docker exec -i automotive-assembly-lab-postgres-1 psql -U factory -d manufacturing -v ON_ERROR_STOP=1
```

Expect `BEGIN`, schema/table/index creation, and `COMMIT`. Stop on `ERROR`. Existing-object notices are fine. Node-RED's chosen application account needs USAGE on schema `opcua`, plus SELECT and INSERT on the table. Use a restricted application account for deployment beyond the local lab.

## 3. Import the Node-RED flow

The PostgreSQL connector **node-red-contrib-postgresql 0.16.2** has already been installed and Node-RED restarted during this session; do not reinstall it.

1. Open <http://localhost:1880>.
2. Menu -> Import -> select file -> choose `node-red/opcua-to-mes.json` from this module. Import once; it creates the **OPC UA samples -> MES (SIMULATED)** tab.
3. Open **MES opcua.telemetry_samples**, then edit its PostgreSQL connection. The host is `automotive-assembly-lab-postgres-1`, port `5432`, database `manufacturing`. Enter your database username/password locally in its Security settings. The supplied flow contains no password.
4. Keep **Split results off** and the SQL query field blank. The validation function supplies `msg.query` and `msg.params`.
5. Open the MQTT connection. Its server is `automotive-assembly-lab-mosquitto-1`, port `1883`; enter existing broker credentials if required. Both MQTT nodes use this connection.
6. Deploy using **Modified Flows** to limit restarts to the changed flow. Check the Debug sidebar for errors.

Container `localhost` refers to that container. Use the container names above inside Node-RED; use `localhost:1883` only for the Windows camera app.

## 4. Start the two Docker services

From `C:\Dev\zebline-local-vision\opcua-source`:

```powershell
docker compose up -d --build
```

```powershell
docker compose ps
```

```powershell
docker compose logs --tail 30 opcua-collector
```

Expected progression: source healthy -> OPC UA subscription active -> `Captured seq=...` -> `MES confirmed event_id=...`.

Only two new services start. The existing lab network must already exist. The source host port is loopback-only, 4841, to avoid assuming port 4840 is free. Change `OPCUA_HOST_PORT` in `.env` if 4841 is occupied.

## 5. Verify persistence, duplicate handling and interruption behavior

Read the database evidence:

```powershell
Get-Content -Raw "C:\Dev\zebline-local-vision\opcua-source\sql\verify.sql" | docker exec -i automotive-assembly-lab-postgres-1 psql -U factory -d manufacturing -v ON_ERROR_STOP=1
```

Acceptance checks:

| Check | Expected evidence |
|---|---|
| Samples reach MES | Rows with `source_id=cell01-opcua-sim`, sequence and UTC timestamps |
| Retry identity | Same source/session/sequence has one row; UUID is deterministic |
| Database acknowledgement | Collector logs `MES confirmed`, not just MQTT publish success |
| Collector restart | `docker compose restart opcua-collector`; pending captured samples are retried from its named volume |
| MES-flow interruption | Disable only this new Node-RED tab and deploy Modified Flows; collector logs pending delivery. Re-enable/deploy; queued samples drain |
| OPC UA source interruption | Stop only `opcua-source`; collector reports disconnect. Start it again; new session ID and baseline appear |
| Existing lab preserved | Existing containers remain running; no ERP writes or production-count updates from this module |

Do not stop PostgreSQL or the existing MQTT broker just to test this module. Do not use `docker compose down -v` if you want to retain queued records.

Counters are cumulative **within a source session**, not per-message production increments. Never sum `good_count` across rows. Three of every 20 simulated sample periods are DOWN; every tenth sequence that is RUN produces a reject. The fixture is deterministic, not a claim about a factory reject rate.

A source session changes after source restart. The first observed sample is a baseline; earlier unobserved events are unknown. Sequence gaps after that baseline are recorded as `gap_before`. Changes missed while OPC UA is disconnected are not reconstructed. A collector offline interval and a database delivery outage are different tests.

For a strict duplicate replay check, keep the collector running, use the same saved event payload (same `event_id`) twice through the result topic, and verify only one row. Do not change the payload while reusing its ID. The SQL unique keys enforce both event UUID and source/session/sequence identity. A concurrent retry can temporarily receive no acknowledgement and will be retried safely.

## 6. Read the same work order from ERP and MES

This optional command supplies the ERP part of the demonstration without creating stock transactions. Configure local `.env` settings:

- `PGHOST=automotive-assembly-lab-postgres-1`, `PGPORT=5432`, `PGDATABASE=manufacturing`.
- `PGUSER`/`PGPASSWORD`: a database role that can SELECT from the new table.
- `ERP_URL=http://host.docker.internal:8080` for the verified Windows Docker ERPNext frontend. Use the correct site URL if your Frappe installation routes sites by hostname.
- `ERP_API_KEY`/`ERP_API_SECRET`: an existing ERPNext user with read access to Work Order. Use HTTPS for a remote ERP service.

After editing `.env`, recreate only the collector to apply its environment:

```powershell
docker compose up -d opcua-collector
```

```powershell
docker compose exec opcua-collector python -m opcua_lab.report MFG-WO-2026-00003
```

The report reads ERP order target/produced quantity and the latest MES snapshot for each associated source session. PostgreSQL runs the query in a read-only transaction; ERP uses GET only. These are sequential reads, not an atomic snapshot. Source counters are not equated with ERP produced quantity, and no automatic discrepancy correction or work-order posting is performed.

## OPC UA information model

Namespace URI: `urn:zebline:automotive:opcua:lab`. Resolve its index dynamically; do not assume namespace 2 on another server.

Browse `Objects -> Cell01`: `Sample`, `GoodCount`, `RejectCount`, `State`, `Sequence`, `SessionId`, `WorkOrder`, `IdealCycleMs`. Stable string NodeIds use `Cell01.<Name>`.

The collector subscribes to **Sample**, a JSON string containing a coherent snapshot. Scalar variables exist for browsing; reading them separately is not atomic. This is a documented lab schema, **not an implementation of the OPC UA ISA-95 companion specification**. A real PLC requires its own approved endpoint, certificate/security configuration and adapter from its tags to this contract.

## Local limits

- Simulated machine data; real OPC UA transport; no physical PLC/robot validation.
- Source uses NoSecurity and anonymous read-only access on isolated/local Docker networking. Do not expose it publicly or connect it to a plant network unchanged.
- Captured events are durable in SQLite. Up to 50,000 unconfirmed events are retained; capacity failures are logged and later sequence gaps are visible. Source changes before capture cannot be recovered.
- The last 1,000 confirmed events remain in the outbox. PostgreSQL retention is not automated.
- MQTT QoS 1 is at-least-once delivery. Database keys suppress duplicates; this is not an end-to-end exactly-once guarantee.
- Missing work-order associations, unknown counter baselines and gaps need review. This module does not calculate OEE from incomplete telemetry.

## Tests

Use a separate Python environment. Runtime dependencies are pinned; the test broker is test-only.

```powershell
python -m pip install -r tests/requirements-test.txt
```

```powershell
python -m unittest discover -s tests -v
```

```powershell
node tests/test_node_red.cjs
```

See `../docs/VALIDATION.md` for what was actually tested before delivery, and what still needs checking on your laptop.

## Sources

- [asyncua project and examples](https://github.com/FreeOpcUa/opcua-asyncio)
- [Paho MQTT Python client](https://github.com/eclipse-paho/paho.mqtt.python)
- [Node-RED PostgreSQL node](https://flows.nodered.org/node/node-red-contrib-postgresql)
- [ERPNext/Frappe REST API](https://docs.frappe.io/framework/user/en/api/rest)
- [ISA-95 series](https://www.isa.org/standards/isa-95-series-of-standards)
- [OPC Foundation ISA-95 overview](https://reference.opcfoundation.org/specs/OPC-10030/4.2.3)
