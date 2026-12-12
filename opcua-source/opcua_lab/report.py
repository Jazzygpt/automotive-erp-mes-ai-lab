"""Read one ERPNext work order and its MES OPC UA evidence. Never post stock."""
import argparse
import json
import os
from urllib.parse import quote, urlsplit
from urllib.request import Request, HTTPRedirectHandler, build_opener
import psycopg
from psycopg.rows import dict_row


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # The API token must only be sent to the explicitly configured endpoint.
        raise ValueError('ERP redirected the API request; configure its final site URL')


def read_work_order(work_order):
    base = os.environ['ERP_URL'].rstrip('/')
    parsed = urlsplit(base)
    if parsed.scheme not in ('http', 'https') or parsed.username or parsed.password:
        raise ValueError('ERP_URL must be an HTTP(S) origin without embedded credentials')
    key, secret = os.environ.get('ERP_API_KEY'), os.environ.get('ERP_API_SECRET')
    if not key or not secret:
        raise ValueError('Set read-only ERP_API_KEY and ERP_API_SECRET locally')
    request = Request(base + '/api/resource/Work%20Order/' + quote(work_order, safe=''),
                      headers={'Authorization': f'token {key}:{secret}', 'Accept': 'application/json'}, method='GET')
    with build_opener(NoRedirect()).open(request, timeout=15) as response:
        order = json.load(response)['data']
    if order.get('name') != work_order:
        raise ValueError('ERP returned a different work order')
    return {k: order.get(k) for k in ('name','production_item','qty','produced_qty','status')}


def read_mes(work_order):
    # libpq reads PGHOST/PGPORT/PGDATABASE/PGUSER/PGPASSWORD from local environment.
    with psycopg.connect(connect_timeout=10, row_factory=dict_row) as connection:
        connection.read_only = True
        return connection.execute('''
            SELECT DISTINCT ON (source_id,session_id)
                source_id, session_id, sequence, work_order, good_count, reject_count,
                state, source_timestamp, stored_at,
                sum(gap_before) OVER (PARTITION BY source_id,session_id) AS observed_missing_samples
            FROM opcua.telemetry_samples WHERE work_order=%s
            ORDER BY source_id,session_id,sequence DESC
        ''', (work_order,)).fetchall()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work_order')
    args = parser.parse_args()
    try:
        order = read_work_order(args.work_order)
        evidence = read_mes(args.work_order)
    except Exception as error:
        # No credentials, connection strings or request headers in terminal output.
        raise SystemExit(f'Read-only report failed ({type(error).__name__}). Check local ERP/PG settings, permissions and work-order ID.')
    print(json.dumps(dict(read_only=True, erp_work_order=order, opcua_latest_by_session=evidence,
                         simulated_telemetry=True, snapshot_is_atomic=False,
                         interpretation='Cumulative source-session counters are evidence, not posted ERP quantities. Do not sum sample rows or infer missing production.',
                         erp_writes=0), default=str, indent=2))


if __name__ == '__main__': main()
