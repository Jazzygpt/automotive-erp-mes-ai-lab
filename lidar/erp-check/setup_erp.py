"""ONE-TIME SETUP. Puts finished parts from an EXISTING work order into the lidar rack slots.

It adds the rack locations, then moves parts that the order already made. It creates no work order,
no item and no new stock. You run this, the lidar system never does.

  --plan   show what would change, change nothing (exit code 3 = something to do)
  --apply  do it
  --undo   move the parts back and switch the rack locations off
"""
import json
import sys
from pathlib import Path

from erp import Erp, ErpError

PREFIX = "LIDAR TEST "
demo = json.loads((Path(__file__).resolve().parent / "demo_rack.json").read_text())
NOTE = f"LIDAR TEST: finished parts from {demo['work_order']} moved to the lidar demo rack"
SLOTS = sorted(demo["erp_stock"])


def quantities(erp, item, warehouses):
    """Quantity of one item in each warehouse."""
    if not warehouses:
        return {}
    rows = erp.find("Bin", ["warehouse", "actual_qty"], [["warehouse", "in", warehouses], ["item_code", "=", item]])
    found = {r["warehouse"]: r["actual_qty"] for r in rows}
    return {w: found.get(w, 0) for w in warehouses}


def main(mode):
    erp = Erp()
    order = erp.trace(demo["work_order"])
    company, item, home = order["company"], order["item"], order["warehouse"]
    print(f"   work order {order['work_order']} ({company}): {order['made']:g} x {item} made")
    wanted = ["RACK", *SLOTS]
    have = {w["warehouse_name"][len(PREFIX):]: w for w in erp.find(
        "Warehouse", ["name", "warehouse_name", "disabled"],
        [["warehouse_name", "in", [PREFIX + w for w in wanted]], ["company", "=", company]])}
    place = {short: w["name"] for short, w in have.items()}     # short name -> ERPNext's own name

    if mode == "--undo":
        moves = erp.find("Stock Entry", ["name"], [["remarks", "=", NOTE], ["docstatus", "=", 1],
                                                   ["company", "=", company]])
        for move in moves:
            erp.update("Stock Entry", move["name"], docstatus=2)
        for name in place.values():
            erp.update("Warehouse", name, disabled=1)
        back = quantities(erp, item, [home])[home]
        print(f"   cancelled {len(moves)} move(s), switched off {len(place)} rack locations")
        print(f"   {home} now holds {back:g} x {item}")
        return 0

    stock = quantities(erp, item, [home, *(place[s] for s in SLOTS if s in place)])
    in_slot = {s: stock.get(place.get(s), 0) for s in SLOTS}
    wrong = [s for s in SLOTS if in_slot[s] not in (0, demo["erp_stock"][s])]
    if wrong:
        raise ErpError("Rack stock was changed by hand in " + ", ".join(wrong) + ". Undo first, then set up again.")
    new_places = [w for w in wanted if w not in have]
    switched_off = [w for w, d in have.items() if d["disabled"]]
    to_move = [s for s in SLOTS if demo["erp_stock"][s] and not in_slot[s]]
    need = sum(demo["erp_stock"][s] for s in to_move)
    if not (new_places or switched_off or to_move):
        print("   the rack is already set up, nothing to change")
        return 0
    if stock[home] < need:
        raise ErpError(f"{home} has only {stock[home]:g} x {item}, but the rack needs {need}")

    if mode == "--plan":
        print(f"   would add {len(new_places)} rack locations named '{PREFIX}...'")
        print(f"   would move {need} of the {stock[home]:g} x {item} from '{home}' into {len(to_move)} slots")
        print("   no work order, item or new stock is created")
        return 3

    if "RACK" in new_places:
        top = erp.find("Warehouse", ["name"], [["company", "=", company], ["is_group", "=", 1],
                                               ["parent_warehouse", "in", ["", None]]])
        place["RACK"] = erp.create(
            "Warehouse", warehouse_name=PREFIX + "RACK", company=company, is_group=1,
            **({"parent_warehouse": top[0]["name"]} if top else {}))["name"]
    for short in switched_off:
        erp.update("Warehouse", place[short], disabled=0)
    for slot in SLOTS:
        if slot in new_places:
            place[slot] = erp.create("Warehouse", warehouse_name=PREFIX + slot, company=company,
                                     parent_warehouse=place["RACK"])["name"]
    if to_move:
        move = erp.create("Stock Entry", stock_entry_type="Material Transfer", purpose="Material Transfer",
                          company=company, remarks=NOTE, docstatus=1,
                          items=[{"item_code": item, "qty": demo["erp_stock"][s], "s_warehouse": home,
                                  "t_warehouse": place[s], "uom": order["uom"], "stock_uom": order["uom"],
                                  "conversion_factor": 1} for s in to_move])
        print(f"   stock transfer {move['name']} done")

    after = quantities(erp, item, [home, *(place[s] for s in SLOTS)])
    if any(after[place[s]] != demo["erp_stock"][s] for s in SLOTS) or after[home] != stock[home] - need:
        raise ErpError("ERPNext stock does not match what was moved")
    print(f"   checked in ERPNext: {sum(demo['erp_stock'].values())} on the rack, {after[home]:g} left in {home}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("--plan", "--apply", "--undo"):
        sys.exit(__doc__)
    try:
        sys.exit(main(sys.argv[1]))
    except ErpError as error:
        print(f"   {error}")
        sys.exit(1)
