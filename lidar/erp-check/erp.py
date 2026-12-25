"""Small ERPNext client. ReadOnlyErp can only read; Erp can also create."""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):      # never send the key to another address
        return None


class ErpError(Exception):
    pass


class ReadOnlyErp:
    def __init__(self):
        self.url = os.getenv("ERP_URL", "http://host.docker.internal:8080").rstrip("/")
        key, secret = os.getenv("ERP_API_KEY", "").strip(), os.getenv("ERP_API_SECRET", "").strip()
        if not key or not secret:
            sys.exit("   erp.env has no API key or secret yet. Fill in both lines and save the file.")
        self._login = f"token {key}:{secret}"
        self._open = urllib.request.build_opener(NoRedirect()).open

    def _call(self, method, path, query=None, body=None):
        url = self.url + urllib.parse.quote(path)
        if query:
            url += "?" + urllib.parse.urlencode(
                {k: v if isinstance(v, (str, int)) else json.dumps(v) for k, v in query.items()})
        request = urllib.request.Request(
            url, method=method, data=None if body is None else json.dumps(body).encode(),
            headers={"Authorization": self._login, "Accept": "application/json",
                     "Content-Type": "application/json"})
        try:
            with self._open(request, timeout=60) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            text = error.read().decode(errors="replace")
            if error.code == 401:
                raise ErpError("ERPNext did not accept the API key or secret in erp.env") from None
            try:
                reply = json.loads(text)
                text = reply.get("exception") or reply.get("message") or text
            except ValueError:
                pass
            if error.code == 403:
                raise ErpError(f"The ERPNext user in erp.env is not allowed to {'read' if method == 'GET' else 'add'} "
                               f"{path.split('/')[3]}. It needs the roles Stock Manager and Item Manager") from None
            raise ErpError(f"{method} {path}: {error.code} {str(text)[:300]}") from None
        except (OSError, ValueError) as error:
            raise ErpError(f"Cannot read ERPNext at {self.url}: {error}") from None

    def find(self, doctype, fields, filters):
        """All matching records (limit_page_length 0 means no limit)."""
        return self._call("GET", f"/api/resource/{doctype}",
                          {"fields": fields, "filters": filters, "limit_page_length": 0})["data"]

    def get(self, doctype, name):
        return self._call("GET", f"/api/resource/{doctype}/{name}")["data"]

    def trace(self, work_order):
        """What an existing work order really made, taken from its posted Manufacture entries."""
        entries = self.find("Stock Entry", ["name"], [["work_order", "=", work_order],
                                                      ["purpose", "=", "Manufacture"], ["docstatus", "=", 1]])
        if not entries:
            raise ErpError(f"Work order {work_order} has no posted production in ERPNext")
        made, kinds = 0, set()
        for entry in entries:
            doc = self.get("Stock Entry", entry["name"])
            for row in doc["items"]:
                if row.get("is_finished_item"):
                    kinds.add((doc["company"], row["item_code"], row["t_warehouse"], row["stock_uom"]))
                    made += row["transfer_qty"]
        if len(kinds) != 1:
            raise ErpError(f"Work order {work_order} did not make one item into one warehouse: {sorted(kinds)}")
        company, item, warehouse, uom = kinds.pop()
        return {"work_order": work_order, "company": company, "item": item, "warehouse": warehouse,
                "uom": uom, "made": made, "entries": sorted(e["name"] for e in entries)}


class Erp(ReadOnlyErp):
    def create(self, doctype, **values):
        return self._call("POST", f"/api/resource/{doctype}", body=values)["data"]

    def update(self, doctype, name, **values):
        return self._call("PUT", f"/api/resource/{doctype}/{name}", body=values)["data"]
