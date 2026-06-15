---
name: auditing-sf-mcp
description: Downloads Salesforce RestApi EventLogFile logs and filters to CLIENT_NAME = '"agentic-api-service"' to audit Hosted MCP server usage. Reports which user IDs are invoking MCP tools, what Salesforce objects are being accessed, request volume, status codes, and anomalies (bulk extractions, after-hours calls, bursts, unusual IPs). Use when asked about Salesforce Hosted MCP activity, which users or agents are calling MCP tools, what data is being accessed via MCP, MCP request volume or errors, or to investigate suspicious or agentic activity in a Salesforce org.
arguments: [start_date, end_date, org]
allowed-tools: Bash
context: fork
---

## Connected Salesforce Orgs

!`sf org list --json 2>/dev/null | python3 -c "import sys,json; orgs=json.load(sys.stdin); [print(f'  - {o.get(\"alias\",\"(no alias)\")} | {o[\"username\"]} | {o[\"instanceUrl\"]} | default={o.get(\"isDefaultUsername\",False)}') for o in orgs.get('result',{}).get('nonScratchOrgs',[])]" 2>/dev/null || echo "  (could not list orgs — run: sf org list)"`

## Supporting files

- [scripts/mcp_audit.py](scripts/mcp_audit.py) — filters RestApi logs to MCP calls, produces audit report
- [security-analysis.md](security-analysis.md) — risk tier model, per-anomaly evaluation guide, and recommended follow-up actions for Step 4
- [examples/sample-output.md](examples/sample-output.md) — example report output and CSV field reference
- [examples/2026-05-28_12_RestApi.csv](examples/2026-05-28_12_RestApi.csv) — sample RestApi log (contains "agentic-api-service" rows)

## Arguments

- `$start_date` — Start of the audit date range (YYYY-MM-DD). Defaults to `TODAY`.
- `$end_date` — End of the audit date range (YYYY-MM-DD), inclusive. Defaults to `$start_date`.
- `$org` — Optional. Org alias or username to target. If provided, skips the org-selection prompt and sets `TARGET_ORG_FLAG="--target-org $org"`.

## Progress checklist

```
- [ ] Step 1: Identify target org
- [ ] Step 2: Query and download RestApi logs
- [ ] Step 2b: Fetch user details for enrichment
- [ ] Step 3: Run mcp_audit.py
- [ ] Step 4: Present findings
```

## Instructions

### Step 1 — Determine target org

Use the org list above.

- If `$org` was provided, set `TARGET_ORG_FLAG="--target-org $org"` and proceed.
- Else if exactly one org has `isDefaultUsername=True`, use it implicitly — set `TARGET_ORG_FLAG=""` and omit `--target-org` from all subsequent commands.
- Otherwise ask the user which alias to target, then set `TARGET_ORG_FLAG="--target-org <alias>"` and include it on every `sf` command below.

### Step 2 — Query and download RestApi logs

Before downloading, clear any leftover CSVs from prior runs:
```bash
rm -f /tmp/sf_event_log_RestApi_*.csv /tmp/sf_user_lookup.json
```

Save the query result to disk, export org credentials, and download all log files in parallel:
```bash
sf data query \
  --query "SELECT Id, EventType, LogDate, LogFileLength, LogFile FROM EventLogFile WHERE EventType = 'RestApi' AND LogDate >= $start_date AND LogDate <= $end_date ORDER BY LogDate DESC LIMIT 2000" \
  --result-format json $TARGET_ORG_FLAG \
  | tee /tmp/sf_elf_query.json

eval $(sf org display --json $TARGET_ORG_FLAG | python3 -c "
import sys, json
d = json.load(sys.stdin)['result']
print(f'export INSTANCE_URL={d[\"instanceUrl\"]}')
print(f'export ACCESS_TOKEN={d[\"accessToken\"]}')
")
```

Download all files in parallel:
```bash
python3 - << 'EOF'
import json, subprocess, os, sys
data = json.load(open('/tmp/sf_elf_query.json'))
records = data['result']['records']
if not records:
    print('No RestApi EventLogFile records found for this date range.')
    sys.exit(0)
if len(records) == 2000:
    print('WARNING: result count hit the 2000-record limit — results may be truncated. Consider narrowing the date range.')
procs = [
    subprocess.Popen([
        'curl', '-s', '-H', f'Authorization: Bearer {os.environ["ACCESS_TOKEN"]}',
        f'{os.environ["INSTANCE_URL"]}{r["LogFile"]}',
        '-o', f'/tmp/sf_event_log_RestApi_{r["Id"]}.csv'
    ])
    for r in records
]
for p in procs:
    p.wait()
print(f'Downloaded {len(procs)} file(s).')
EOF
```

If the script prints "No RestApi EventLogFile records found", tell the user and stop.

### Step 2b — Fetch user details for enrichment

Collect the unique user IDs from the downloaded logs and query the User object:

```bash
USER_IDS=$(python3 -c "
import csv, glob
ids = set()
for p in glob.glob('/tmp/sf_event_log_RestApi_*.csv'):
    for r in csv.DictReader(open(p)):
        uid = r.get('USER_ID_DERIVED', '').strip()
        if uid:
            ids.add(uid)
ids = [i for i in ids if i]
if ids:
    print(','.join(f\"'{i}'\" for i in ids))
")
```

```bash
if [ -n "$USER_IDS" ]; then
  sf data query \
    --query "SELECT Id, Name, Email, Title, Department, Profile.Name, UserType FROM User WHERE Id IN ($USER_IDS)" \
    --result-format json $TARGET_ORG_FLAG \
    | python3 -c "
import sys, json
data = json.load(sys.stdin)
lookup = {r['Id']: r for r in data.get('result', {}).get('records', [])}
json.dump(lookup, open('/tmp/sf_user_lookup.json', 'w'))
print(f'Fetched {len(lookup)} user record(s).')
"
fi
```

### Step 3 — Run MCP audit

```bash
python3 .claude/skills/auditing-sf-mcp/scripts/mcp_audit.py \
  '/tmp/sf_event_log_RestApi_*.csv' \
  /tmp/sf_user_lookup.json
```

### Step 4 — Present findings

Render the Summary and Per-Request Detail sections from the script output verbatim.

For the Security Analysis, work **exclusively from the Anomalies section** — each anomaly already embeds the relevant row details (timestamp, user, resource, IP, query, etc.). Do not re-read or re-process the Per-Request Detail table; it is provided for the human auditor's reference only.

Read [security-analysis.md](security-analysis.md) for the risk tier model, per-anomaly evaluation guide, and recommended follow-up actions.
