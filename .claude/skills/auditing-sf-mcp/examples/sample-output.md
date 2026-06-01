# Sample Output — sf-event-logs (MCP Audit)

This is an example of what a well-formed response looks like when the skill runs successfully.

---

## Salesforce Hosted MCP Audit — 2026-05-28

**Org:** prod-org (mycompany.my.salesforce.com)
**ApiTotalUsage log files:** 1
**RestApi log files (for join):** 1

---

```
=== Salesforce Hosted MCP Audit ===
Total MCP calls: 4
  (from 8203 total ApiTotalUsage rows)

Unique users: 1
      4  agent-user@mycompany.com

MCP resources called (2 unique):
      3  /v64.0/query
      1  /v66.0/platform-mcp-context/user-info

Salesforce objects accessed:
      3  Opportunity
      1  (none)

Status codes: {'200': 4}

=== Per-Request Detail ===
Timestamp                    User                           Resource                               Object        St     ms   Bytes  Rows
---------------------------------------------------------------------------------------------------------------------------------------
2026-05-28T22:34:23.136Z     agent-user@mycompany.com       /v66.0/platform-mcp-context/user-info  (none)       200   1627    1279
2026-05-28T22:34:44.061Z     agent-user@mycompany.com       /v64.0/query                           Opportunity  200     66      42
2026-05-28T22:34:56.065Z     agent-user@mycompany.com       /v64.0/query                           Opportunity  200     66     504     6
2026-05-28T22:35:30.246Z     agent-user@mycompany.com       /v64.0/query                           Opportunity  200     65    8085    86

=== Anomalies ===
  ⚠  High concentration: 'agent-user@mycompany.com' made 4/4 calls (100%)
  ⚠  After-hours calls (outside 06:00–22:00 UTC): 4 call(s)
```

---

## Key fields used from each event type

### ApiTotalUsage CSV (MCP identification)

| Field | Description |
|-------|-------------|
| `API_CLIENT_CATEGORY` | `SALESFORCE_HOSTED_MCP` identifies MCP calls |
| `REQUEST_ID` | Join key to RestApi log |
| `USER_NAME` | Username of the caller |
| `API_RESOURCE` | MCP tool path (e.g. `/v66.0/platform-mcp-context/user-info`) |
| `ENTITY_NAME` | Salesforce object accessed (e.g. `Opportunity`) |
| `STATUS_CODE` | HTTP response code |
| `CLIENT_NAME` | API client (e.g. `agentic-api-service`); unexpected values warrant investigation |
| `CLIENT_IP` | Originating IP address; multiple IPs per user or non-corporate IPs are flagged |
| `TIMESTAMP_DERIVED` | ISO 8601 timestamp (UTC) |

### RestApi CSV (performance enrichment, joined via REQUEST_ID)

| Field | Description |
|-------|-------------|
| `REQUEST_ID` | Join key to ApiTotalUsage log |
| `URI` | Full API path (`/services/data/v64.0/...`) |
| `RUN_TIME` | Total wall-clock time (ms); >5000ms flagged as slow |
| `CPU_TIME` | Salesforce server CPU time (ms) |
| `RESPONSE_SIZE` | Response payload size (bytes); >1MB flagged as large |
| `ROWS_PROCESSED` | Records returned or affected; >1000 flagged as bulk extraction |
| `EXCEPTION_MESSAGE` | Error detail for failed requests |
| `QUERY` | SOQL query string; shown in per-request table, analyzed for broad/unsafe patterns |

### Anomaly thresholds (configurable at top of mcp_audit.py)

| Constant | Default | Meaning |
|----------|---------|---------|
| `HIGH_RUN_TIME_MS` | 5000 | Flag calls slower than this (ms) |
| `HIGH_ROW_COUNT` | 1000 | Flag calls returning more rows than this |
| `HIGH_RESPONSE_BYTES` | 1,000,000 | Flag responses larger than this (bytes) |
| `BURST_WINDOW_SECS` | 120 | Window for burst detection (seconds) |
| `BURST_MIN_CALLS` | 5 | Minimum calls within window to trigger burst flag |
