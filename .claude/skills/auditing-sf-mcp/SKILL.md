---
name: auditing-sf-mcp
description: Audits Salesforce Hosted MCP server usage by querying EventLogFile. Identifies MCP calls via ApiTotalUsage (API_CLIENT_CATEGORY = SALESFORCE_HOSTED_MCP), enriches them with performance detail from RestApi logs via REQUEST_ID join. Use when asked about Salesforce Hosted MCP activity, which users are invoking MCP tools, what Salesforce objects are being accessed via MCP, or to investigate suspicious MCP usage patterns.
when_to_use: When the user asks about Salesforce Hosted MCP server usage, which users or agents are calling MCP tools, what data is being accessed via MCP, MCP request volume or errors, or to audit agentic activity in a Salesforce org.
arguments: [start_date, end_date, username, org]
allowed-tools: Bash
context: fork
---

## Connected Salesforce Orgs

!`sf org list --json 2>/dev/null | python3 -c "import sys,json; orgs=json.load(sys.stdin); [print(f'  - {o.get(\"alias\",\"(no alias)\")} | {o[\"username\"]} | {o[\"instanceUrl\"]} | default={o.get(\"isDefaultUsername\",False)}') for o in orgs.get('result',{}).get('nonScratchOrgs',[])]" 2>/dev/null || echo "  (could not list orgs — run: sf org list)"`

## Supporting files

- [scripts/mcp_audit.py](scripts/mcp_audit.py) — joins ApiTotalUsage + RestApi CSVs, filters to MCP rows, produces audit report
- [security-analysis.md](security-analysis.md) — risk tier model, per-anomaly evaluation guide, and recommended follow-up actions for Step 4
- [examples/sample-output.md](examples/sample-output.md) — example report output and CSV field reference
- [examples/2026-05-28_12_ApiTotalUsage.csv](examples/2026-05-28_12_ApiTotalUsage.csv) — sample ApiTotalUsage log (contains SALESFORCE_HOSTED_MCP rows)
- [examples/2026-05-28_12_RestApi.csv](examples/2026-05-28_12_RestApi.csv) — sample RestApi log (joinable via REQUEST_ID)

## Arguments

- `$start_date` — Start of the audit date range (YYYY-MM-DD). Defaults to `TODAY`.
- `$end_date` — End of the audit date range (YYYY-MM-DD), inclusive. Defaults to `$start_date`.
- `$username` — Optional. If provided, filters the report to a single user (`USER_NAME` column in CSV). Applied after download, not in SOQL.
- `$org` — Optional. Org alias or username to target. If provided, skips the org-selection prompt and sets `TARGET_ORG_FLAG="--target-org $org"`.

## Progress checklist

```
- [ ] Step 1: Identify target org
- [ ] Step 2a: Query and download ApiTotalUsage logs
- [ ] Step 2b: Query and download RestApi logs (same date range)
- [ ] Step 3: Run mcp_audit.py
- [ ] Step 4: Present findings
```

## Instructions

### Step 1 — Determine target org

Use the org list above.

- If `$org` was provided, set `TARGET_ORG_FLAG="--target-org $org"` and proceed.
- Else if exactly one org has `isDefaultUsername=True`, use it implicitly — set `TARGET_ORG_FLAG=""` and omit `--target-org` from all subsequent commands.
- Otherwise ask the user which alias to target, then set `TARGET_ORG_FLAG="--target-org <alias>"` and include it on every `sf` command below.

### Step 2a — Query and download ApiTotalUsage logs

Before downloading, clear any leftover CSVs from prior runs:
```bash
rm -f /tmp/sf_event_log_ApiTotalUsage_*.csv /tmp/sf_event_log_RestApi_*.csv
```

```bash
sf data query \
  --query "SELECT Id, EventType, LogDate, LogFileLength, LogFile FROM EventLogFile WHERE EventType = 'ApiTotalUsage' AND LogDate >= $start_date AND LogDate <= $end_date ORDER BY LogDate DESC LIMIT 50" \
  --result-format json $TARGET_ORG_FLAG
```

If no results, tell the user and stop.

Get org credentials:
```bash
INSTANCE_URL=$(sf org display --json $TARGET_ORG_FLAG | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['result']['instanceUrl'])")
ACCESS_TOKEN=$(sf org display --json $TARGET_ORG_FLAG | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['result']['accessToken'])")
```

Download each file (prefix filename with `ApiTotalUsage`):
```bash
curl -s -H "Authorization: Bearer $ACCESS_TOKEN" "$INSTANCE_URL<LogFile_path>" -o /tmp/sf_event_log_ApiTotalUsage_<Id>.csv
```

### Step 2b — Query and download RestApi logs for the same date range

```bash
sf data query \
  --query "SELECT Id, EventType, LogDate, LogFileLength, LogFile FROM EventLogFile WHERE EventType = 'RestApi' AND LogDate >= $start_date AND LogDate <= $end_date ORDER BY LogDate DESC LIMIT 50" \
  --result-format json $TARGET_ORG_FLAG
```

Download each file (prefix filename with `RestApi`):
```bash
curl -s -H "Authorization: Bearer $ACCESS_TOKEN" "$INSTANCE_URL<LogFile_path>" -o /tmp/sf_event_log_RestApi_<Id>.csv
```

If no RestApi logs exist for the range, proceed — the audit will still report MCP calls without performance enrichment.

### Step 3 — Run MCP audit

```bash
python3 .claude/skills/auditing-sf-mcp/scripts/mcp_audit.py \
  '/tmp/sf_event_log_ApiTotalUsage_*.csv' \
  '/tmp/sf_event_log_RestApi_*.csv'
```

If `$username` was provided, pass it as a third argument:
```bash
python3 .claude/skills/auditing-sf-mcp/scripts/mcp_audit.py \
  '/tmp/sf_event_log_ApiTotalUsage_*.csv' \
  '/tmp/sf_event_log_RestApi_*.csv' \
  '$username'
```

### Step 4 — Present findings

Render the Summary and Per-Request Detail sections from the script output verbatim.

For the Security Analysis, work **exclusively from the Anomalies section** — each anomaly already embeds the relevant row details (timestamp, user, resource, IP, query, etc.). Do not re-read or re-process the Per-Request Detail table; it is provided for the human auditor's reference only.

Read [security-analysis.md](security-analysis.md) for the risk tier model, per-anomaly evaluation guide, and recommended follow-up actions.
