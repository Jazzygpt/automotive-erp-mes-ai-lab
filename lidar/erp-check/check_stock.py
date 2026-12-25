"""Compares the latest lidar scan with ERPNext stock. Reads only: it cannot change either system.

Usage: check_stock.py <latest_scan.json> <report.csv>
"""
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from erp import ErpError, ReadOnlyErp

PREFIX = "LIDAR TEST "
MAX_AGE_MINUTES = 60

OK, MISSING, UNRECORDED, RESCAN, ERP_ERROR = (
    "OK", "MISSING STOCK", "UNRECORDED STOCK", "SCAN AGAIN", "CHECK ERP")
ACTION = {
    OK: "",
    MISSING: "ERP has stock, lidar sees an empty slot: go and look",
    UNRECORDED: "Lidar sees a carton, ERP has nothing: find out what it is",
    RESCAN: "Lidar could not see: no conclusion",
    ERP_ERROR: "ERP shows negative stock: fix the record first",
}


def judge(state, qty):
    """One slot: what the lidar saw against what ERP says."""
    if qty < 0:
        return ERP_ERROR
    if state == "UNKNOWN":
        return RESCAN           # never accuse anyone on a view we did not have
    if state == "OCCUPIED":
        return OK if qty > 0 else UNRECORDED
    if state == "EMPTY":
        return MISSING if qty > 0 else OK
    raise ValueError(f"Unknown lidar state {state}")


def erp_stock(erp, slots, company):
    """Quantity in each slot. A slot ERP does not know is an error, never zero."""
    places = {}
    for w in erp.find("Warehouse", ["name", "warehouse_name"],
                      [["warehouse_name", "in", [PREFIX + s for s in slots]], ["disabled", "=", 0],
                       ["company", "=", company]]):
        slot = w["warehouse_name"][len(PREFIX):]
        places[slot] = w["name"]
    unknown = sorted(set(slots) - set(places))
    if unknown:
        raise ErpError("ERPNext has no location for slot(s): " + ", ".join(unknown))
    qty = dict.fromkeys(places.values(), 0.0)
    for row in erp.find("Bin", ["warehouse", "actual_qty"], [["warehouse", "in", list(qty)]]):
        qty[row["warehouse"]] += row["actual_qty"]
    return {slot: qty[name] for slot, name in places.items()}


def main(scan_file, report_file):
    text = Path(scan_file).read_text(encoding="utf-8-sig").strip()
    if not text:
        raise ErpError("The MES has no scan of the demo rack yet")
    scan = json.loads(text)
    age = (datetime.now(timezone.utc) - datetime.fromisoformat(scan["scanned_at"])).total_seconds() / 60
    if age > MAX_AGE_MINUTES:
        raise ErpError(f"The latest scan is {age:.0f} minutes old. Scan again before comparing")
    slots = {s["id"]: s for s in scan["slots"]}
    demo = json.loads((Path(__file__).resolve().parent / "demo_rack.json").read_text())
    erp = ReadOnlyErp()
    order = erp.trace(demo["work_order"])
    stock = erp_stock(erp, list(slots), order["company"])
    result = {s: judge(slots[s]["state"], stock[s]) for s in sorted(slots)}

    print(f"   work order {order['work_order']}: {order['made']:g} x {order['item']} made ({order['company']})")
    print(f"   scan {scan['scan_id']}, simulated\n")
    print(f"   {'Slot':<6}{'ERP stock':<11}{'Lidar sees':<12}Result")
    print("   " + "-" * 47)
    for s, verdict in result.items():
        print(f"   {s:<6}{stock[s]:<11g}{slots[s]['state']:<12}{verdict}")
    with open(report_file, "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f)
        out.writerow(["work_order", "item", "scan_id", "scanned_at", "slot", "erp_qty", "lidar", "result", "what_to_do"])
        for s, verdict in result.items():
            out.writerow([order["work_order"], order["item"], scan["scan_id"], scan["scanned_at"], s, stock[s], slots[s]["state"], verdict, ACTION[verdict]])

    print("\n   To do list:")
    for s, verdict in result.items():
        if verdict != OK:
            print(f"   {s}  {verdict}. {ACTION[verdict]}")

    # The demo rack has known mistakes planted in ERP, so we can mark the answer
    accused = {s: v for s, v in result.items() if v not in (OK, RESCAN)}
    caught = sum(accused.get(s) == v for s, v in demo["planted"].items())
    false_alarms = len(accused.keys() - demo["planted"].keys())
    print(f"\n   Planted mistakes caught: {caught} of {len(demo['planted'])}   false alarms: {false_alarms}")
    return 0 if caught == len(demo["planted"]) and not false_alarms else 1


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1], sys.argv[2]))
    except ErpError as error:
        print(f"   {error}")
        sys.exit(1)
