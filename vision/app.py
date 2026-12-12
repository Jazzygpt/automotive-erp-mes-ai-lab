"""Run on the user's Windows laptop: live DroidCam + CPU YOLO11."""
import hashlib
import json
import os
from pathlib import Path
import threading
import time
from datetime import datetime, timezone
from uuid import uuid4

from core import Store, jpeg_from_chunks, outcome

ROOT = Path(__file__).resolve().parent


def main():
    from dotenv import load_dotenv
    load_dotenv(ROOT / '.env')
    # Set before importing the inference stack.
    os.environ.setdefault('OMP_NUM_THREADS', '2')
    os.environ.setdefault('YOLO_CONFIG_DIR', str(ROOT / 'model-config'))
    import cv2
    import numpy as np
    import requests
    import torch
    import ultralytics
    from ultralytics import YOLO

    torch.set_num_threads(2)
    cv2.setNumThreads(1)
    camera = os.getenv('CAMERA_URL', '').strip()
    if not camera or 'YOUR_PHONE_IP' in camera:
        raise ValueError('Set CAMERA_URL in your local .env to the working DroidCam URL')
    expected = os.getenv('EXPECTED_CLASS', 'bottle')
    confidence = float(os.getenv('CONFIDENCE', '0.5'))
    interval = max(0.5, float(os.getenv('INTERVAL_SECONDS', '1')))
    imgsz = int(os.getenv('IMAGE_SIZE', '320'))
    if not 0.05 <= confidence <= 1 or imgsz not in (320, 416, 640):
        raise ValueError('Use confidence 0.05–1 and image size 320, 416 or 640')
    mqtt_enabled = os.getenv('MQTT_ENABLED', 'false').lower() == 'true'
    auto_record = os.getenv('AUTO_RECORD', 'false').lower() == 'true'
    data_dir = ROOT / 'results'
    data_dir.mkdir(exist_ok=True)
    store = Store(data_dir / 'inspections.sqlite3')
    model_path = ROOT / 'yolo11n.pt'
    print('Loading YOLO11 nano on CPU. The first run downloads the model.', flush=True)
    model = YOLO(str(model_path))
    if expected not in model.names.values():
        raise ValueError('EXPECTED_CLASS must be a model class, for example bottle, cup, person or cell phone')
    weights_hash = hashlib.sha256(model_path.read_bytes()).hexdigest()
    lock, stop = threading.Lock(), threading.Event()
    state = {'image': None, 'event': None, 'time': 0, 'error': '', 'notice': '',
             'mqtt': 'disabled — results saved locally' if not mqtt_enabled else 'waiting for results'}

    def record(event, image):
        # Same analysed frame has the same UUID; pressing S twice never duplicates it.
        key = event['inspection_id']
        if store.save(event):
            (data_dir / (key + '.json')).write_text(json.dumps(event, indent=2), encoding='utf-8')
            if not cv2.imwrite(str(data_dir / (key + '.jpg')), image):
                raise OSError('Inspection stored, but annotated image could not be saved')
            print(f"SAVED {key}: {event['outcome']}", flush=True)
            return 'Inspection saved locally'
        return 'This frame was already saved'

    def inspect_loop():
        while not stop.is_set():
            started = time.monotonic()
            try:
                with requests.get(camera, stream=True, timeout=(4, 8)) as response:
                    response.raise_for_status()
                    raw = jpeg_from_chunks(response.iter_content(4096))
                captured_at = datetime.now(timezone.utc).isoformat()
                frame = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
                if frame is None:
                    raise ValueError('Camera image could not be decoded')
                began = time.perf_counter()
                result = model.predict(frame, imgsz=imgsz, conf=confidence,
                                       device='cpu', max_det=100, verbose=False)[0]
                inference_ms = round((time.perf_counter() - began) * 1000, 2)
                detections = [dict(class_id=int(b.cls.item()), label=result.names[int(b.cls.item())],
                                   confidence=float(b.conf.item()), bbox_xyxy=b.xyxy[0].tolist())
                              for b in result.boxes]
                event = dict(schema_version='1.0', inspection_id=str(uuid4()), captured_at=captured_at,
                             inspected_at=datetime.now(timezone.utc).isoformat(),
                             camera_id=os.getenv('CAMERA_ID', 'droidcam-01'),
                             cell_id=os.getenv('CELL_ID', 'cell01'),
                             work_order=os.getenv('WORK_ORDER') or None,
                             part_serial=os.getenv('PART_SERIAL') or None,
                             model='yolo11n.pt', model_version=ultralytics.__version__,
                             weights_sha256=weights_hash, image_sha256=hashlib.sha256(raw).hexdigest(),
                             expected_class=expected, confidence_threshold=confidence,
                             outcome=outcome(detections, expected, confidence), detections=detections,
                             inference_ms=inference_ms, image_width=frame.shape[1], image_height=frame.shape[0],
                             simulated=False, rule='object_presence_v1', inference_location='laptop_cpu',
                             inference_image_size=imgsz)
                annotated = result.plot()
                notice = record(event, annotated) if auto_record else None
                with lock:
                    state.update(image=annotated, event=event, time=time.monotonic(), error='')
                    if notice: state['notice'] = notice
            except Exception as exc:
                with lock:
                    state['error'] = f'{type(exc).__name__}: {exc}'
                print('Camera/inference:', exc, flush=True)
            stop.wait(max(0.1, interval - (time.monotonic() - started)))

    def mqtt_loop():
        from mqtt_transport import deliver
        while not stop.is_set():
            for event in store.pending():
                if stop.is_set(): break
                try:
                    deliver(event, timeout=5)
                    store.confirm(event['inspection_id'])
                    with lock: state['mqtt'] = 'MES confirmed: ' + event['inspection_id'][:8]
                except Exception as exc:
                    with lock: state['mqtt'] = 'Pending MES: ' + str(exc)
                    break
            stop.wait(10)

    threading.Thread(target=inspect_loop, daemon=True).start()
    if mqtt_enabled:
        threading.Thread(target=mqtt_loop, daemon=True).start()
    title = 'Zebline | YOLO11 Local Vision | S = save | Q = quit'
    cv2.namedWindow(title, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(title, 1000, 760)
    print('Camera:', camera, '\nFocus the camera window: S saves one inspection; Q quits.', flush=True)
    try:
        while not stop.is_set():
            with lock:
                snap = dict(state)
            img = snap['image']
            if img is None:
                img = np.zeros((480, 800, 3), dtype=np.uint8)
            else:
                img = img.copy()
            # Display fits a small laptop; original coordinates stay in the JSON.
            scale = min(960 / img.shape[1], 540 / img.shape[0])
            img = cv2.resize(img, (int(img.shape[1]*scale), int(img.shape[0]*scale)))
            canvas = np.zeros((img.shape[0]+160, max(960, img.shape[1]), 3), dtype=np.uint8)
            canvas[160:160+img.shape[0], :img.shape[1]] = img
            event = snap['event']
            stale = event is None or bool(snap['error']) or time.monotonic()-snap['time'] > max(5, interval*3)
            count = store.counts()
            headline = 'Waiting for camera / first inference...' if event is None else (
                f"{expected}: {event['outcome']} | {event['inference_ms']:.0f} ms | {len(event['detections'])} objects")
            if stale and event is not None: headline = 'STALE FRAME - saving blocked | ' + headline
            lines = [headline,
                     f"S: save inspection  |  Q: quit  |  Saved: {count['saved']}  MES confirmed: {count['mes_confirmed']}",
                     'MQTT: ' + snap['mqtt'],
                     snap['error'] or snap['notice'] or 'Point at a bottle, cup, phone or person. This is object detection, not defect inspection.']
            for i, line in enumerate(lines):
                cv2.putText(canvas, line[:115], (12, 28+i*34), cv2.FONT_HERSHEY_SIMPLEX,
                            0.53, (80, 130, 255) if stale else (210, 240, 220), 1, cv2.LINE_AA)
            cv2.imshow(title, canvas)
            key = cv2.waitKey(50) & 0xff
            if key in (ord('q'), 27) or cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1:
                break
            if key == ord('s'):
                try:
                    notice = 'No fresh inspection to save yet' if stale else record(event, snap['image'])
                except Exception as exc:
                    notice = str(exc)
                with lock: state['notice'] = notice
    finally:
        stop.set()
        cv2.destroyAllWindows()
        print('Stopped. Saved inspections remain in:', data_dir)


if __name__ == '__main__':
    main()
