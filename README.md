# auditing-sf-mcp

A [Claude Code skill](https://code.claude.com/docs/en/skills) that makes agentic activity in Salesforce orgs visible. Without it, MCP tool calls appear in `RestApi` event logs alongside millions of other API calls with no way to isolate them. This skill filters to `CLIENT_NAME = "agentic-api-service"` (the value Salesforce uses for Hosted MCP calls), enriches the results with user details, and produces a focused audit report — who is calling MCP tools, what Salesforce objects they're accessing, and what looks anomalous — backed by a documented risk framework.

## Prerequisites

- [Claude Code](https://claude.ai/code) installed
- `sf` CLI authenticated to at least one org (`sf org login web` or `sf org login jwt`)
- Python 3.8+ available in PATH
- The [Event Monitoring add-on](https://developer.salesforce.com/docs/atlas.en-us.object_reference.meta/object_reference/sforce_api_objects_eventlogfile.htm) enabled on your org (logs have a ~24h delay)

## Installation

Copy the skill directory into your project's `.claude/skills/` folder:

```bash
cp -r .claude/skills/auditing-sf-mcp /your-project/.claude/skills/
```

Or clone this repo directly into a project that already has a `.claude/` directory.

### Permissions

The skill runs `sf`, `curl`, and `python3`. Add these to your project's `.claude/settings.json` before the first run to avoid permission prompts:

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

If you prefer to approve each tool call interactively on first run, you can skip this — Claude Code will prompt you.

## Usage

Invoke the skill from Claude Code:

```
/auditing-sf-mcp                                          # today's MCP audit
/auditing-sf-mcp 2026-05-28                               # specific date
/auditing-sf-mcp 2026-05-28 2026-05-30                    # date range
/auditing-sf-mcp 2026-05-28 2026-05-28 my-org-alias       # specific org
```

**Arguments** (all optional):
| # | Argument | Format | Default | Description |
|---|----------|--------|---------|-------------|
| 1 | `start_date` | YYYY-MM-DD | today | Start of audit date range |
| 2 | `end_date` | YYYY-MM-DD | `start_date` | End of audit date range (inclusive) |
| 3 | `org` | alias or username | (default org) | Target a specific org; skips the org-selection prompt |

## What it reports

1. **Summary** — total MCP calls, unique users (by Salesforce user ID), resources/tools called, Salesforce objects accessed, status code breakdown, source IPs
2. **Per-request table** — each MCP call with timestamp, user ID, URI, object, status, run time, response size, rows processed, and SOQL query
3. **Security analysis** — each anomaly evaluated against a risk tier model (Critical / High / Medium / Low) with concrete recommended follow-up actions

The risk framework lives in [`security-analysis.md`](.claude/skills/auditing-sf-mcp/security-analysis.md). It covers sensitive object classification, IP pattern analysis, SOQL content evaluation, and error burst interpretation — the skill applies this reasoning automatically, not just raw data.

See [`examples/sample-output.md`](.claude/skills/auditing-sf-mcp/examples/sample-output.md) for an example of the full output.

## Try it without a Salesforce connection

The [`examples/`](.claude/skills/auditing-sf-mcp/examples/) directory contains a sample `RestApi` CSV. You can run the audit script locally against it to see what the output looks like before setting up org credentials:

```bash
python3 .claude/skills/auditing-sf-mcp/scripts/mcp_audit.py \
  '.claude/skills/auditing-sf-mcp/examples/2026-05-28_12_RestApi.csv'
```

To test with real traffic patterns, replace the sample CSV with an export from your own org.

## How it works

The skill downloads `RestApi` event logs for the requested date range and filters them to rows where `CLIENT_NAME = "agentic-api-service"` — the value Salesforce uses for Hosted MCP calls. All relevant fields (URI, object, performance metrics, SOQL query, IP) are present in those rows directly, so no join to a second log type is needed.

The skill uses `context: fork`, which runs it in a subagent — keeping your main conversation context clean and allowing the skill to work with large log files without filling up your context window.

## File structure

```
.claude/skills/auditing-sf-mcp/
├── SKILL.md                             # Skill definition and step-by-step instructions
├── security-analysis.md                 # Risk tier model and anomaly evaluation guide
├── scripts/
│   └── mcp_audit.py                     # Audit script (configurable thresholds at top of file)
└── examples/
    ├── sample-output.md                 # Example report output and CSV field reference
    └── 2026-05-28_12_RestApi.csv        # Sample RestApi log for local testing
```
