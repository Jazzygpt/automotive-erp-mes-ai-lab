# Zebline local YOLO11 — Windows quick start

No Colab, cloud account, Docker, CUDA or paid service is required.
The pretrained YOLO11 nano model runs on your laptop's CPU.

## Verified status (11 December 2026)

The owner previously ran a local DroidCam-to-YOLO test. The PostgreSQL connector and inspection table are now installed in the existing lab. A committed database acknowledgement from the camera flow is still awaiting laptop verification. See [the remaining connection steps](../docs/Finish_Vision_Connection.md).

## Start now

1. Copy this folder's contents to `C:\Dev\zebline-local-vision`, preserving any existing `.env` and results. If using a ZIP, extract it fully first.
2. Keep DroidCam open on your phone, on the same Wi-Fi as the laptop. If `.env` does not exist, copy `.env.example` to `.env`. Set `CAMERA_URL` in `.env` to your working DroidCam URL before launching.
3. Double-click **START_LOCAL.cmd** in the extracted folder.
4. The first launch installs CPU PyTorch and other packages in a separate `.venv`
   folder and downloads `yolo11n.pt`. Downloads can take several minutes and
   need internet access and disk space. Subsequent launches reuse the installation.
5. An inspection window opens with boxes and labels over the camera image.
   Point at a bottle, cup or phone. Click the window so it has keyboard focus.
6. Press **S** to record the currently analysed frame; press **Q** to quit.

You should see labels such as `bottle 0.82`. The header's DETECTED/NOT_DETECTED
refers specifically to the configured expected class (bottle by default).
Other recognized classes are also shown. This is object detection, not a
validated quality decision or a guarantee that an object is present/absent.

Defaults: `yolo11n.pt`, CPU, two inference threads, 320 inference image size,
at most one inference per second. Actual speed depends on your laptop.
The camera preview is sampled; it is not intended to run at 30 FPS.

Set `CAMERA_URL` in your local `.env` to the URL shown in DroidCam. The template contains `YOUR_PHONE_IP`; replace it before launching. Existing local `.env` settings should be preserved.

## Saved results

Pressing S stores a real inspection in:

- `results/<inspection-id>.jpg` — annotated image.
- `results/<inspection-id>.json` — model, confidence, bounding boxes, timestamps
  and optional work-order/serial references.
- `results/inspections.sqlite3` — local inspection log and delivery state.

Each analysed frame has one UUID. Repeated S presses for the same frame do not
duplicate its record. A newly analysed frame has a different UUID.
Live preview samples are not records until saved. To record every analysed
sample, set `AUTO_RECORD=true` in `.env` and restart. Samples are NOT production
quantities: none of this code changes good/reject counts, stock or ERP orders.
Automatic recording saves an image/JSON for every sample, so leave it off for
the first test and monitor disk space if enabling it.

The camera timestamp is frame-receipt time on the laptop, not a hardware timestamp.
Model and source-frame hashes are recorded for traceability. Only the annotated
image, not the original camera JPEG bytes, is saved as an image file.

## Configuration

The launcher creates `.env` from `.env.example` on its first run.
Open `.env` with Notepad, edit, save and restart the app.

| Setting | Default / purpose |
| --- | --- |
| CAMERA_URL | Your working DroidCam URL; update if the phone IP changes |
| EXPECTED_CLASS | `bottle`; alternatives include `cup`, `person`, `cell phone` |
| CONFIDENCE | `0.5` |
| IMAGE_SIZE | `320`; use `640` for more detail at higher CPU cost |
| INTERVAL_SECONDS | `1`; raise to `2` or `3` to reduce CPU demand |
| AUTO_RECORD | `false`; S records one analysed frame |
| WORK_ORDER / PART_SERIAL | Optional real MES identifiers; blank initially |
| MQTT_ENABLED | `false` until you configure your broker/Node-RED |

## Connect your existing MQTT → Node-RED → PostgreSQL pipeline

The camera and local recording work independently of these services. Once the
window is working, the integration path is ready to configure:

1. In your existing MES database, execute `sql/001_inspection_results.sql` once.
   It adds the `vision.inspection_results` table without changing production data.
2. In Node-RED, install `node-red-contrib-postgresql` if missing, then import
   `node-red/inspection-flow.json`.
3. Set the flow's MQTT nodes to your actual broker and its PostgreSQL node to
   your MES database. Keep PostgreSQL **Split results disabled**, query blank.
4. The DB role needs USAGE on `vision` and SELECT/INSERT on the new table.
5. Deploy the new flow. In local `.env`, set `MQTT_ENABLED=true`, actual broker
   host/port/credentials, and restart this app. No credentials are included here.
6. Press S. The window shows local saved count first and MES-confirmed count
   only after Node-RED reports a matching committed database row.

All locally saved unconfirmed inspections are eligible for delivery when MQTT
is enabled, including ones saved before enabling it. The background worker
retries pending delivery approximately every 10 seconds between batches.

Default result topic: `factory/lab/cell01/inspection/result`.
Default acknowledgement topic: `factory/lab/cell01/inspection/ack`.

QoS 1 and unique inspection IDs handle retransmissions. A broker PUBACK alone
does not count as a database commit. Node-RED sends the application-level ack
only after its PostgreSQL query succeeds. Broker ACLs should restrict publishing
on the ack topic to Node-RED. Use TLS for remote brokers.

If Node-RED is in Docker, its `localhost` is the container, not the laptop:
use your Docker service names in the Node-RED connection settings. The Python
app normally uses `localhost` with the broker's published host port.

```sql
SELECT inspection_id, captured_at, outcome, event->'detections' AS detections
FROM vision.inspection_results ORDER BY stored_at DESC LIMIT 10;
```

## If something fails

- **No Python:** install 64-bit Python 3.11 or 3.12 from https://www.python.org/downloads/windows/,
  enable Add Python to PATH, then rerun the launcher. The launcher does not install Python itself.
- **Installation error:** keep the terminal open and share the final error lines.
  Do not delete your results folder. Installation progress appears in the terminal.
- **Camera error:** first reopen the camera URL in Chrome. Check the IP in DroidCam
  and `.env`; restart DroidCam if required. Close the previous browser video tab
  if the phone/app struggles with multiple clients. Camera errors trigger retries.
- **Model download fails:** internet access is required for first setup. The model
  stays in this folder after downloading; inference itself is then local.
- **Slow laptop:** change INTERVAL_SECONDS to 2 or 3 and keep IMAGE_SIZE=320.
- **Stale frame:** S is blocked until a fresh successful inspection is available.
- **MQTT pending:** local recording still works. Check broker credentials, Node-RED
  Debug panel and database permissions. The app never claims MES success without an ack.
- **Window does not open:** share the terminal error. Run on Windows desktop,
  not headless WSL. Do not install `opencv-python-headless` for this viewer.

## What was checked

Helper tests validate JPEG parsing, presence rules, durable local recording,
duplicate suppression, retry eligibility and database-confirmation state.
The imported Node-RED function checks pass, including parameterized SQL and
rejection of invalid outcomes. Python files compile.

This repository copy has not been launched against your laptop/camera from the preparation workspace. The earlier local test demonstrated inference, not inspection accuracy. The complete live MQTT/database path and moved-folder setup still require verification on your laptop. Test results use explicit test
fixtures; this app has no simulated-image or fake-inference fallback.

Sources: https://docs.ultralytics.com/quickstart/ and
https://docs.ultralytics.com/modes/predict/ . Dependency ranges are used for
installation; the launcher records the resolved versions in installed-versions.txt.
