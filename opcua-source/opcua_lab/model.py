"""A coherent PLC sample and deterministic, session-scoped identity."""
import json
from datetime import datetime, timezone
from uuid import UUID, uuid5, NAMESPACE_URL

NAMESPACE = "urn:zebline:automotive:opcua:lab"
SCHEMA = "zebline.opcua.sample.v1"


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def validate_sample(sample):
    if sample.get("schema_version") != SCHEMA or sample.get("simulated") is not True:
        raise ValueError("Only the declared simulated OPC UA sample schema is accepted")
    UUID(sample["session_id"])
    for key in ("source_id", "cell_id"):
        if not isinstance(sample[key], str) or not 1 <= len(sample[key]) <= 128:
            raise ValueError(f"Invalid {key}")
    for key in ("sequence", "good_count", "reject_count"):
        if type(sample[key]) is not int or not 0 <= sample[key] <= 2**53 - 1:
            raise ValueError(f"Invalid {key}")
    if sample["state"] not in ("RUN", "DOWN"):
        raise ValueError("Invalid machine state")
    cycle = sample["ideal_cycle_ms"]
    if type(cycle) is not int or cycle <= 0:
        raise ValueError("Invalid ideal cycle")
    stamp = datetime.fromisoformat(sample["source_timestamp"].replace("Z", "+00:00"))
    if stamp.utcoffset() is None:
        raise ValueError("Timestamp needs an explicit timezone")
    wo = sample.get("work_order")
    if wo is not None and (not isinstance(wo, str) or len(wo) > 128):
        raise ValueError("Invalid work order reference")
    return sample


def make_sample(session_id, sequence, good, reject, state, interval, source_id, cell_id, work_order):
    return validate_sample(dict(
        schema_version=SCHEMA, simulated=True, source_id=source_id, cell_id=cell_id,
        session_id=session_id, sequence=sequence, good_count=good, reject_count=reject,
        state=state, ideal_cycle_ms=int(interval * 1000), source_timestamp=utc_now(),
        work_order=work_order or None,
    ))


def event_id(sample):
    identity = json.dumps([sample["source_id"], sample["session_id"], sample["sequence"]], separators=(",", ":"))
    return str(uuid5(NAMESPACE_URL, "zebline-opcua:" + identity))
