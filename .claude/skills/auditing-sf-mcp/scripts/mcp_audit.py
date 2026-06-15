#!/usr/bin/env python3
"""Audit Salesforce Hosted MCP server usage from RestApi event logs.

Usage: python3 mcp_audit.py <rest_glob> [users_json]

  rest_glob   glob for RestApi CSVs, e.g. '/tmp/sf_event_log_RestApi_*.csv'
  users_json  optional path to user lookup JSON produced by SKILL.md Step 2b

Output: summary report, per-request detail table, anomaly flags.
"""
import csv
import collections
import glob
import json
import sys
from datetime import datetime

MCP_CLIENT = '"agentic-api-service"'  # literal value in RestApi CLIENT_NAME column, quotes included
HIGH_RUN_TIME_MS = 5000       # Salesforce p99 API latency ~2s; 5s flags genuinely slow calls
HIGH_ROW_COUNT = 1000         # SOQL governor limit is 50k, but >1k rows via MCP warrants review
HIGH_RESPONSE_BYTES = 1_000_000  # 1MB is a large MCP payload; most tool calls return <100KB
BURST_WINDOW_SECS = 120       # 2-min window catches rapid automation without flagging slow loops
BURST_MIN_CALLS = 5           # fewer than 5 calls in 2 min is normal interactive use
DETAIL_ROW_LIMIT = 200        # cap per-request table rows sent to LLM; full data still in CSVs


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


def load_user_lookup(path):
    """Return dict of {sf_id: user_record} or {} on any failure."""
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return {}


def display_user(uid, user_lookup):
    """Return a human-readable label for a Salesforce user ID."""
    rec = user_lookup.get(uid)
    if not rec:
        return uid
    name = (rec.get("Name") or "").strip()
    email = (rec.get("Email") or "").strip()
    if name and email:
        return f"{uid} ({name}, {email})"
    if name:
        return f"{uid} ({name})"
    return uid


def main():
    rest_glob = sys.argv[1] if len(sys.argv) > 1 else "/tmp/sf_event_log_RestApi_*.csv"
    users_json = sys.argv[2] if len(sys.argv) > 2 else None
    user_lookup = load_user_lookup(users_json) if users_json else {}

    all_rows = load_csvs(rest_glob)
    mcp_rows = [r for r in all_rows if r.get("CLIENT_NAME") == MCP_CLIENT]

    if not mcp_rows:
        print(f"No {MCP_CLIENT} rows found in RestApi logs.")
        return

    # Pre-parse timestamps once
    for r in mcp_rows:
        r["_epoch"], r["_hour"] = parse_ts(r.get("TIMESTAMP_DERIVED", ""))

    # ── Summary ──────────────────────────────────────────────────────────────
    print("=== Salesforce Hosted MCP Audit ===")
    print(f"Total MCP calls: {len(mcp_rows)}")
    print(f"  (from {len(all_rows)} total RestApi rows)")

    users = collections.Counter(r.get("USER_ID_DERIVED", "unknown") for r in mcp_rows)
    print(f"\nUnique users: {len(users)}")
    for user, count in users.most_common():
        print(f"  {count:5d}  {display_user(user, user_lookup)}")

    resources = collections.Counter(r.get("URI", "unknown") for r in mcp_rows)
    print(f"\nMCP resources called ({len(resources)} unique):")
    for res, count in resources.most_common():
        print(f"  {count:5d}  {res}")

    entities = collections.Counter(r.get("ENTITY_NAME", "").strip() or "(none)" for r in mcp_rows)
    print(f"\nSalesforce objects accessed:")
    for obj, count in entities.most_common():
        print(f"  {count:5d}  {obj}")

    statuses = collections.Counter(r.get("STATUS_CODE", "?") for r in mcp_rows)
    print(f"\nStatus codes: {dict(statuses)}")

    source_ips = collections.Counter(r.get("CLIENT_IP", "").strip() or "(unknown)" for r in mcp_rows)
    print(f"\nSource IPs (CLIENT_IP):")
    for ip, count in source_ips.most_common():
        print(f"  {count:5d}  {ip}")

    # ── Per-request table ─────────────────────────────────────────────────────
    print(f"\n=== Per-Request Detail ===")
    detail_rows = mcp_rows[:DETAIL_ROW_LIMIT]
    truncated = len(mcp_rows) - len(detail_rows)
    if truncated:
        print(f"(showing {len(detail_rows)} of {len(mcp_rows)} rows — {truncated} omitted; full data in /tmp/sf_event_log_RestApi_*.csv)")
    header = (
        f"{'Timestamp':<28} {'User':<40} {'URI':<50} {'Object':<20} "
        f"{'St':>3} {'ms':>6} {'Bytes':>8} {'Rows':>6}  {'IP':<18} Query"
    )
    print(header)
    print("-" * len(header))
    for r in detail_rows:
        query = r.get("QUERY", "").replace("\n", " ").strip()
        uid = r.get("USER_ID_DERIVED", "")
        user_label = display_user(uid, user_lookup)[:40]
        print(
            f"{r.get('TIMESTAMP_DERIVED',''):<28} "
            f"{user_label:<40} "
            f"{r.get('URI',''):<50} "
            f"{(r.get('ENTITY_NAME','').strip() or '(none)'):<20} "
            f"{r.get('STATUS_CODE','')!s:>3} "
            f"{r.get('RUN_TIME','')!s:>6} "
            f"{r.get('RESPONSE_SIZE','')!s:>8} "
            f"{r.get('ROWS_PROCESSED','')!s:>6}  "
            f"{r.get('CLIENT_IP',''):<18} "
            f"{query}"
        )

    # ── Anomaly helpers ───────────────────────────────────────────────────────
    def row_detail(r):
        uid = r.get("USER_ID_DERIVED", "?")
        parts = [
            f"  ts={r.get('TIMESTAMP_DERIVED','?')[:19]}",
            f"user={display_user(uid, user_lookup)}",
            f"uri={r.get('URI','?')}",
        ]
        obj = r.get("ENTITY_NAME", "").strip()
        if obj:
            parts.append(f"object={obj}")
        parts.append(f"status={r.get('STATUS_CODE','?')}")
        ip = r.get("CLIENT_IP", "").strip()
        if ip:
            parts.append(f"ip={ip}")
        rt = r.get("RUN_TIME", "").strip()
        if rt:
            parts.append(f"ms={rt}")
        rows = r.get("ROWS_PROCESSED", "").strip()
        if rows:
            parts.append(f"rows={rows}")
        size = r.get("RESPONSE_SIZE", "").strip()
        if size:
            parts.append(f"bytes={size}")
        query = r.get("QUERY", "").replace("\n", " ").strip()
        if query:
            parts.append(f"query={query}")
        exc = r.get("EXCEPTION_MESSAGE", "").strip()
        if exc:
            parts.append(f"error={exc}")
        return "  " + "  ".join(parts)

    # ── Single-pass anomaly collection ────────────────────────────────────────
    anomalies = []
    total = len(mcp_rows)

    top_user, top_count = users.most_common(1)[0]
    if top_count / total > 0.5:
        anomalies.append(f"High concentration: {display_user(top_user, user_lookup)!r} made {top_count}/{total} calls ({top_count/total:.0%})")

    user_ips = collections.defaultdict(set)
    user_rows_map = collections.defaultdict(list)  # all rows per user, for multi-IP detail
    after_hours = []
    errors = []

    for r in mcp_rows:
        user = r.get("USER_ID_DERIVED", "unknown")
        ip = r.get("CLIENT_IP", "").strip()
        status = r.get("STATUS_CODE", "")

        user_rows_map[user].append(r)

        if ip:
            user_ips[user].add(ip)

        hour = r["_hour"]
        if hour is not None and (hour < 6 or hour >= 22):
            after_hours.append(r)

        if status.startswith(("4", "5")):
            errors.append(r)

        try:
            rt = int(r.get("RUN_TIME") or 0)
            if rt > HIGH_RUN_TIME_MS:
                anomalies.append(f"Slow call ({rt}ms)\n{row_detail(r)}")
        except ValueError:
            pass

        try:
            rows = int(r.get("ROWS_PROCESSED") or 0)
            if rows > HIGH_ROW_COUNT:
                anomalies.append(f"Bulk extraction ({rows} rows)\n{row_detail(r)}")
        except ValueError:
            pass

        try:
            size = int(r.get("RESPONSE_SIZE") or 0)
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
            detail_lines = "\n".join(row_detail(r) for r in user_rows_map[user])
            anomalies.append(
                f"Multiple source IPs for '{display_user(user, user_lookup)}': {', '.join(sorted(ips))}\n{detail_lines}"
            )

    # Burst detection — two-pointer sliding window, O(n) per user
    user_calls_map = {
        user: sorted([r for r in rows if r["_epoch"] is not None], key=lambda r: r["_epoch"])
        for user, rows in user_rows_map.items()
    }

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
                    f"Call burst: '{display_user(user, user_lookup)}' made {len(window)} calls within {BURST_WINDOW_SECS}s "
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
