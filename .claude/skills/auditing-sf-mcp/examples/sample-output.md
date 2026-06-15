# Sample Output — sf-event-logs (MCP Audit)

This is an example of what a well-formed response looks like when the skill runs successfully.

---

## Salesforce Hosted MCP Audit — 2026-05-28

**Org:** prod-org (mycompany.my.salesforce.com)
**RestApi log files:** 1

---

```
=== Salesforce Hosted MCP Audit ===
Total MCP calls: 4
  (from 8195 total RestApi rows)

Unique users: 1
      4  005Hs00000IHqdlIAD (Jane Smith, jane.smith@mycompany.com)

MCP resources called (2 unique):
      3  /services/data/v64.0/query
      1  /services/data/v66.0/platform-mcp-context/user-info

Salesforce objects accessed:
      3  Opportunity
      1  (none)

Status codes: {'200': 4}

Source IPs (CLIENT_IP):
      4  52.7.152.248

=== Per-Request Detail ===
Timestamp                    User                                     URI                                                Object                St     ms    Bytes   Rows  IP                 Query
-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
2026-05-28T22:34:23.137Z     005Hs00000IHqdlIAD (Jane Smith, jane.smith@mycompany.com) /services/data/v66.0/platform-mcp-context/user-info (none)               200   1627     1279         52.7.152.248
2026-05-28T22:34:44.062Z     005Hs00000IHqdlIAD (Jane Smith, jane.smith@mycompany.com) /services/data/v64.0/query                         Opportunity          200     66       42         52.7.152.248
2026-05-28T22:34:56.067Z     005Hs00000IHqdlIAD (Jane Smith, jane.smith@mycompany.com) /services/data/v64.0/query                         Opportunity          200     66      504      6  52.7.152.248
2026-05-28T22:35:30.247Z     005Hs00000IHqdlIAD (Jane Smith, jane.smith@mycompany.com) /services/data/v64.0/query                         Opportunity          200     65     8085     86  52.7.152.248

=== Anomalies ===
  ⚠  High concentration: '005Hs00000IHqdlIAD (Jane Smith, jane.smith@mycompany.com)' made 4/4 calls (100%)
  ⚠  After-hours calls (outside 06:00–22:00 UTC, verify org timezone): 4 call(s)
```

---

## Key fields used from RestApi event logs

| Field | Description |
|-------|-------------|
| `CLIENT_NAME` | `"agentic-api-service"` (with quotes) identifies MCP calls |
| `USER_ID_DERIVED` | 18-char Salesforce user record ID of the caller |
| `URI` | Full API path (e.g. `/services/data/v64.0/query`) |
| `ENTITY_NAME` | Salesforce object accessed (e.g. `Opportunity`) |
| `STATUS_CODE` | HTTP response code |
| `CLIENT_IP` | Originating IP address; multiple IPs per user or non-corporate IPs are flagged |
| `RUN_TIME` | Total wall-clock time (ms); >5000ms flagged as slow |
| `CPU_TIME` | Salesforce server CPU time (ms) |
| `RESPONSE_SIZE` | Response payload size (bytes); >1MB flagged as large |
| `ROWS_PROCESSED` | Records returned or affected; >1000 flagged as bulk extraction |
| `EXCEPTION_MESSAGE` | Error detail for failed requests |
| `QUERY` | SOQL query string; shown in per-request table, analyzed for broad/unsafe patterns |
| `TIMESTAMP_DERIVED` | ISO 8601 timestamp (UTC) |

### Anomaly thresholds (configurable at top of mcp_audit.py)

| Constant | Default | Meaning |
|----------|---------|---------|
| `HIGH_RUN_TIME_MS` | 5000 | Flag calls slower than this (ms) |
| `HIGH_ROW_COUNT` | 1000 | Flag calls returning more rows than this |
| `HIGH_RESPONSE_BYTES` | 1,000,000 | Flag responses larger than this (bytes) |
| `BURST_WINDOW_SECS` | 120 | Window for burst detection (seconds) |
| `BURST_MIN_CALLS` | 5 | Minimum calls within window to trigger burst flag |
| `DETAIL_ROW_LIMIT` | 200 | Max rows printed in Per-Request Detail table; full data remains in /tmp CSVs |
