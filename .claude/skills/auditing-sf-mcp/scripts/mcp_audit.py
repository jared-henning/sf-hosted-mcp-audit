#!/usr/bin/env python3
"""Audit Salesforce Hosted MCP server usage by joining ApiTotalUsage and RestApi event logs.

Usage: python3 mcp_audit.py <atu_glob> <rest_glob> [username]

  atu_glob   glob for ApiTotalUsage CSVs, e.g. '/tmp/sf_event_log_ApiTotalUsage_*.csv'
  rest_glob  glob for RestApi CSVs,      e.g. '/tmp/sf_event_log_RestApi_*.csv'
  username   optional; filter report to one user (matched against USER_NAME column)

Output: summary report, per-request detail table, anomaly flags.
"""
import csv
import collections
import glob
import sys
from datetime import datetime, timezone

MCP_CATEGORY = "SALESFORCE_HOSTED_MCP"
HIGH_RUN_TIME_MS = 5000    # calls over 5s are flagged as slow; adjust for your org's baseline
HIGH_ROW_COUNT = 1000      # calls returning more rows than this are flagged as bulk extractions
HIGH_RESPONSE_BYTES = 1_000_000  # 1MB response threshold
BURST_WINDOW_SECS = 120    # calls within this window from the same user are flagged as a burst
BURST_MIN_CALLS = 5        # minimum calls within the window to trigger burst flag


def load_csvs(pattern):
    rows = []
    for path in sorted(glob.glob(pattern)):
        with open(path) as f:
            rows.extend(list(csv.DictReader(f)))
    return rows


def parse_ts(ts_derived):
    """Return (epoch_float, hour_utc_int) or (None, None) on parse failure."""
    try:
        dt = datetime.fromisoformat(ts_derived.replace("Z", "+00:00"))
        return dt.timestamp(), dt.hour
    except Exception:
        return None, None


def main():
    atu_glob = sys.argv[1] if len(sys.argv) > 1 else "/tmp/sf_event_log_ApiTotalUsage_*.csv"
    rest_glob = sys.argv[2] if len(sys.argv) > 2 else "/tmp/sf_event_log_RestApi_*.csv"
    username_filter = sys.argv[3] if len(sys.argv) > 3 else None

    atu_rows = load_csvs(atu_glob)

    mcp_rows = [r for r in atu_rows if r.get("API_CLIENT_CATEGORY") == MCP_CATEGORY]
    if username_filter:
        mcp_rows = [r for r in mcp_rows if r.get("USER_NAME", "") == username_filter]

    if not mcp_rows:
        msg = f"No {MCP_CATEGORY} rows found in ApiTotalUsage logs"
        print(msg + (f" for user {username_filter!r}." if username_filter else "."))
        return

    # Only load RestApi rows whose REQUEST_ID we actually need
    mcp_request_ids = {r["REQUEST_ID"] for r in mcp_rows}
    rest_by_id = {}
    for path in sorted(glob.glob(rest_glob)):
        with open(path) as f:
            for row in csv.DictReader(f):
                if row.get("REQUEST_ID") in mcp_request_ids:
                    rest_by_id[row["REQUEST_ID"]] = row

    # Join and pre-parse timestamps once
    joined = []
    for r in mcp_rows:
        rest = rest_by_id.get(r["REQUEST_ID"], {})
        merged = {**r, **{f"REST_{k}": v for k, v in rest.items()}}
        merged["_epoch"], merged["_hour"] = parse_ts(r.get("TIMESTAMP_DERIVED", ""))
        joined.append(merged)

    # ── Summary ──────────────────────────────────────────────────────────────
    print(f"=== Salesforce Hosted MCP Audit ===")
    if username_filter:
        print(f"Filtered to user: {username_filter}")
    print(f"Total MCP calls: {len(mcp_rows)}")
    print(f"  (from {len(atu_rows)} total ApiTotalUsage rows)")

    users = collections.Counter(r.get("USER_NAME", "unknown") for r in mcp_rows)
    print(f"\nUnique users: {len(users)}")
    for user, count in users.most_common():
        print(f"  {count:5d}  {user}")

    resources = collections.Counter(r.get("API_RESOURCE", "unknown") for r in mcp_rows)
    print(f"\nMCP resources called ({len(resources)} unique):")
    for res, count in resources.most_common():
        print(f"  {count:5d}  {res}")

    entities = collections.Counter(r.get("ENTITY_NAME", "").strip() or "(none)" for r in mcp_rows)
    print(f"\nSalesforce objects accessed:")
    for obj, count in entities.most_common():
        print(f"  {count:5d}  {obj}")

    statuses = collections.Counter(r.get("STATUS_CODE", "?") for r in mcp_rows)
    print(f"\nStatus codes: {dict(statuses)}")

    client_names = collections.Counter(r.get("CLIENT_NAME", "").strip() or "(unknown)" for r in mcp_rows)
    print(f"\nAPI clients (CLIENT_NAME):")
    for name, count in client_names.most_common():
        print(f"  {count:5d}  {name}")

    source_ips = collections.Counter(r.get("CLIENT_IP", "").strip() or "(unknown)" for r in mcp_rows)
    print(f"\nSource IPs (CLIENT_IP):")
    for ip, count in source_ips.most_common():
        print(f"  {count:5d}  {ip}")

    # ── Per-request table ─────────────────────────────────────────────────────
    print(f"\n=== Per-Request Detail ===")
    header = (
        f"{'Timestamp':<28} {'User':<35} {'Resource':<40} {'Object':<20} "
        f"{'St':>3} {'ms':>6} {'Bytes':>8} {'Rows':>6}  {'IP':<18} {'Client':<25} Query"
    )
    print(header)
    print("-" * len(header))
    for r in joined:
        query = r.get("REST_QUERY", "").replace("\n", " ").strip()
        print(
            f"{r.get('TIMESTAMP_DERIVED',''):<28} "
            f"{r.get('USER_NAME',''):<35} "
            f"{r.get('API_RESOURCE',''):<40} "
            f"{(r.get('ENTITY_NAME','').strip() or '(none)'):<20} "
            f"{r.get('STATUS_CODE','')!s:>3} "
            f"{r.get('REST_RUN_TIME','')!s:>6} "
            f"{r.get('REST_RESPONSE_SIZE','')!s:>8} "
            f"{r.get('REST_ROWS_PROCESSED','')!s:>6}  "
            f"{r.get('CLIENT_IP',''):<18} "
            f"{r.get('CLIENT_NAME',''):<25} "
            f"{query}"
        )

    # ── Anomaly helpers ───────────────────────────────────────────────────────
    def row_detail(r):
        parts = [
            f"  ts={r.get('TIMESTAMP_DERIVED','?')[:19]}",
            f"user={r.get('USER_NAME','?')}",
            f"resource={r.get('API_RESOURCE','?')}",
        ]
        obj = r.get("ENTITY_NAME", "").strip()
        if obj:
            parts.append(f"object={obj}")
        parts.append(f"status={r.get('STATUS_CODE','?')}")
        ip = r.get("CLIENT_IP", "").strip()
        if ip:
            parts.append(f"ip={ip}")
        client = r.get("CLIENT_NAME", "").strip()
        if client:
            parts.append(f"client={client}")
        rt = r.get("REST_RUN_TIME", "").strip()
        if rt:
            parts.append(f"ms={rt}")
        rows = r.get("REST_ROWS_PROCESSED", "").strip()
        if rows:
            parts.append(f"rows={rows}")
        size = r.get("REST_RESPONSE_SIZE", "").strip()
        if size:
            parts.append(f"bytes={size}")
        query = r.get("REST_QUERY", "").replace("\n", " ").strip()
        if query:
            parts.append(f"query={query}")
        exc = r.get("REST_EXCEPTION_MESSAGE", "").strip()
        if exc:
            parts.append(f"error={exc}")
        return "  " + "  ".join(parts)

    # ── Single-pass anomaly collection ────────────────────────────────────────
    anomalies = []
    total = len(mcp_rows)

    # Single user dominance
    top_user, top_count = users.most_common(1)[0]
    if top_count / total > 0.5:
        anomalies.append(f"High concentration: {top_user!r} made {top_count}/{total} calls ({top_count/total:.0%})")

    # Multiple CLIENT_NAME values (reuse counter from summary)
    named = {k: v for k, v in client_names.items() if k != "(unknown)"}
    if len(named) > 1:
        anomalies.append(
            f"Multiple CLIENT_NAME values seen: {', '.join(named.keys())} — confirm all are in approved integration catalog"
        )

    # Per-row checks in one pass
    user_ips = collections.defaultdict(set)
    after_hours = []
    errors = []

    for r in joined:
        user = r.get("USER_NAME", "unknown")
        ip = r.get("CLIENT_IP", "").strip()
        status = r.get("STATUS_CODE", "")

        if ip:
            user_ips[user].add(ip)

        hour = r["_hour"]
        if hour is not None and (hour < 6 or hour >= 22):
            after_hours.append(r)

        if status.startswith(("4", "5")):
            errors.append(r)

        try:
            rt = int(r.get("REST_RUN_TIME") or 0)
            if rt > HIGH_RUN_TIME_MS:
                anomalies.append(f"Slow call ({rt}ms)\n{row_detail(r)}")
        except ValueError:
            pass

        try:
            rows = int(r.get("REST_ROWS_PROCESSED") or 0)
            if rows > HIGH_ROW_COUNT:
                anomalies.append(f"Bulk extraction ({rows} rows)\n{row_detail(r)}")
        except ValueError:
            pass

        try:
            size = int(r.get("REST_RESPONSE_SIZE") or 0)
            if size > HIGH_RESPONSE_BYTES:
                anomalies.append(f"Large response ({size:,} bytes)\n{row_detail(r)}")
        except ValueError:
            pass

    for e in errors:
        anomalies.append(f"Error {e.get('STATUS_CODE')} response\n{row_detail(e)}")

    if after_hours:
        detail_lines = "\n".join(row_detail(r) for r in after_hours)
        anomalies.append(
            f"After-hours calls (outside 06:00–22:00 UTC, verify org timezone): {len(after_hours)} call(s)\n{detail_lines}"
        )

    for user, ips in user_ips.items():
        if len(ips) > 1:
            affected = [r for r in joined if r.get("USER_NAME") == user]
            detail_lines = "\n".join(row_detail(r) for r in affected)
            anomalies.append(
                f"Multiple source IPs for '{user}': {', '.join(sorted(ips))}\n{detail_lines}"
            )

    # Burst detection — two-pointer sliding window, O(n) per user
    user_calls_map = collections.defaultdict(list)
    for r in joined:
        if r["_epoch"] is not None:
            user_calls_map[r.get("USER_NAME", "unknown")].append(r)

    for user, timed_rows in user_calls_map.items():
        timed_rows.sort(key=lambda r: r["_epoch"])
        left = 0
        for right in range(len(timed_rows)):
            while timed_rows[right]["_epoch"] - timed_rows[left]["_epoch"] > BURST_WINDOW_SECS:
                left += 1
            if right - left + 1 >= BURST_MIN_CALLS:
                window = timed_rows[left:right + 1]
                detail_lines = "\n".join(row_detail(r) for r in window)
                anomalies.append(
                    f"Call burst: '{user}' made {len(window)} calls within {BURST_WINDOW_SECS}s "
                    f"starting {timed_rows[left].get('TIMESTAMP_DERIVED','?')[:19]}\n{detail_lines}"
                )
                break

    print(f"\n=== Anomalies ===")
    if anomalies:
        for a in anomalies:
            print(f"  ⚠  {a}")
    else:
        print("  None detected.")


if __name__ == "__main__":
    main()
