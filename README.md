# auditing-sf-mcp

A [Claude Code skill](https://code.claude.com/docs/en/skills) that audits **Salesforce Hosted MCP server usage** by querying `EventLogFile`.

It identifies MCP calls in `ApiTotalUsage` logs (via `API_CLIENT_CATEGORY = SALESFORCE_HOSTED_MCP`), then enriches each call with performance detail from `RestApi` logs using a `REQUEST_ID` join. The result is a focused audit report: who is invoking MCP tools, what Salesforce objects are being accessed, how those calls are performing, and any anomalies worth investigating.

## Prerequisites

- [Claude Code](https://claude.ai/code) installed
- `sf` CLI authenticated to at least one org (`sf org login web` or `sf org login jwt`)
- Python 3.8+ available in PATH

## Installation

Copy the skill directory into your project's `.claude/skills/` folder:

```bash
cp -r .claude/skills/auditing-sf-mcp /your-project/.claude/skills/
```

Or clone this repo directly into a project that already has a `.claude/` directory.

### Required permissions

The skill runs `sf`, `curl`, and `python3`. When Claude Code prompts you to allow these, approve them — or add them to your project's `.claude/settings.json` in advance:

```json
{
  "permissions": {
    "allow": [
      "Bash(sf *)",
      "Bash(curl *)",
      "Bash(python3 *)"
    ]
  }
}
```

## Usage

Invoke the skill from Claude Code:

```
/auditing-sf-mcp                                                       # today's MCP audit
/auditing-sf-mcp 2026-05-28                                            # specific date
/auditing-sf-mcp 2026-05-28 2026-05-30                                 # date range
/auditing-sf-mcp 2026-05-28 2026-05-28 user@example.com                # filter to one user
/auditing-sf-mcp 2026-05-28 2026-05-28 "" my-org-alias                 # specific org, no user filter
/auditing-sf-mcp 2026-05-28 2026-05-28 user@example.com my-org-alias   # user filter + specific org
```

**Arguments** (all optional):
| # | Argument | Format | Default | Description |
|---|----------|--------|---------|-------------|
| 1 | `start_date` | YYYY-MM-DD | today | Start of audit date range |
| 2 | `end_date` | YYYY-MM-DD | `start_date` | End of audit date range (inclusive) |
| 3 | `username` | email | (all users) | Filter results to a single user (`USER_NAME` column; applied after download, not in SOQL) |
| 4 | `org` | alias or username | (default org) | Target a specific org; skips the org-selection prompt |

## What it reports

1. **Summary** — total MCP calls, unique users, resources/tools called, Salesforce objects accessed, status code breakdown
2. **Per-request table** — each MCP call with timestamp, user, resource, object, status, run time, response size, and rows processed
3. **Anomalies** — single user dominating traffic, 4xx/5xx errors with exception detail, slow calls (>5000ms), bulk extractions, after-hours activity, burst patterns, multiple source IPs

See [`examples/sample-output.md`](.claude/skills/auditing-sf-mcp/examples/sample-output.md) for an example of the full output.

## How it works

The skill downloads two event log types for the requested date range:

- **`ApiTotalUsage`** — identifies which calls came from `SALESFORCE_HOSTED_MCP`
- **`RestApi`** — provides performance detail for those same calls

The two are joined on `REQUEST_ID` (a shared field present in both CSV formats) and the combined data is processed by [`scripts/mcp_audit.py`](.claude/skills/auditing-sf-mcp/scripts/mcp_audit.py).

The skill uses `context: fork`, which runs it in a subagent — keeping your main conversation context clean and allowing the skill to work with large log files without filling up your context window.

> **Note on `EventLogFile` availability:** Event logs are typically available with a 24-hour delay and require the [Event Monitoring add-on](https://developer.salesforce.com/docs/atlas.en-us.object_reference.meta/object_reference/sforce_api_objects_eventlogfile.htm) to be enabled on your org.

## Sample data

The [`examples/`](.claude/skills/auditing-sf-mcp/examples/) directory contains sample CSV files for reference and local testing. These files contain illustrative data — replace them with exports from your own org if you want to test against real traffic patterns.

## File structure

```
.claude/skills/auditing-sf-mcp/
├── SKILL.md                             # Skill definition and instructions
├── security-analysis.md                 # Risk tier model and anomaly evaluation guide
├── scripts/
│   └── mcp_audit.py                     # Audit script (join + report)
└── examples/
    ├── sample-output.md                 # Example report output and field reference
    ├── 2026-05-28_12_ApiTotalUsage.csv  # Sample ApiTotalUsage log
    └── 2026-05-28_12_RestApi.csv        # Sample RestApi log
```
