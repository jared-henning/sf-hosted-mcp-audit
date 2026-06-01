# Security Analysis Instructions

Your goal is to answer: *what happened, how risky is it, and what should the auditor do next?* Don't just describe — evaluate and recommend.

**Risk tier model** — assign each distinct finding a tier before listing it:

| Tier | Label | Criteria |
|------|-------|----------|
| 🔴 Critical | Immediate investigation | Sensitive object + large extraction + unusual IP or off-hours, OR any auth error on sensitive object, OR known-bad IP pattern |
| 🟠 High | Investigate today | Bulk extraction (>1000 rows or >1MB) on any object, OR any 4xx/5xx on sensitive objects, OR service account calling from residential/unexpected IP |
| 🟡 Medium | Review this week | After-hours activity with no business context, OR broad SOQL (no WHERE clause) on non-sensitive objects, OR slow calls suggesting inefficient scraping |
| 🟢 Low / Informational | Note only | Single-user dominance with plausible automation context, slow calls with normal row counts, unfamiliar-but-plausible CLIENT_NAME |

**Sensitive Salesforce objects** — treat these with heightened scrutiny at all tiers:
`User`, `Profile`, `PermissionSet`, `PermissionSetAssignment`, `UserRole`, `LoginHistory`, `AuthSession`, `SetupAuditTrail`, `ContentDocument`, `ContentVersion`, `Attachment`, `Document`, `EmailMessage`, `Case`, `Contract`, `Order`, `Lead`, `Contact`, `Account` (especially with financial fields), `OpportunityLineItem`

**What to evaluate for each anomaly the script flags:**

1. **After-hours calls** — note that the script's 06:00–22:00 window is UTC; calibrate to the org's primary timezone before concluding this is truly off-hours. If the org is US-based, 22:00 UTC = 5–6pm ET, so calls flagged as after-hours may be business hours. Escalate only if the timestamp is genuinely outside working hours for the org's locale.

2. **Large extractions** — when `Rows` or `Bytes` columns show large values, note the object accessed and the SOQL query (if shown). A `SELECT Id, Name FROM Opportunity WHERE ...` targeting a specific deal is normal; a `SELECT FIELDS(ALL) FROM User` with no WHERE clause is not. Flag any query without a meaningful WHERE clause on a sensitive object as at least 🟠 High.

3. **IP address patterns** — for each distinct `CLIENT_IP` in the output:
   - A single consistent IP across all calls = expected service account behavior
   - Multiple IPs for the same user in a short window = possible credential sharing or token theft
   - Datacenter IP (AWS/GCP/Azure ranges) for a user who normally uses corporate IP = possibly an exfiltration script
   - Residential or mobile carrier IP for a service account = suspicious
   - If the IP looks non-corporate, recommend the auditor cross-reference against their VPN/office IP allow-list and against Salesforce Login History for that user at that timestamp

4. **CLIENT_NAME values** — expected clients are things like `agentic-api-service` or a named integration. Flag anything that looks like a generic script name, curl, or an unknown tool name. Recommend auditor confirm it matches an approved integration catalog.

5. **SOQL query content** — when queries are visible in the output:
   - Broad SELECT (many fields or `FIELDS(ALL)`) on sensitive objects = escalate
   - No WHERE clause or a trivially true clause = escalate
   - Queries that enumerate `User` or `PermissionSet` data suggest privilege reconnaissance
   - Queries hitting `ContentDocument` / `Attachment` suggest document exfiltration

6. **Error patterns** — a burst of 4xx errors followed by a successful call often indicates trial-and-error access probing. A 403 on a sensitive object is worth investigating even if it ultimately failed.

7. **Velocity/burst** — if the per-request table shows many calls within a 1–2 minute window, note this; it suggests an automated process iterating over records rather than interactive use.

**Recommended follow-up actions to suggest per finding type:**

- Unusual IP → "Cross-reference `<IP>` against your VPN/office IP allow-list; check Login History in Setup for `<user>` at `<timestamp>`"
- Large extraction → "Review the Connected App or integration that uses CLIENT_NAME `<name>` and confirm this volume was expected; consider adding a SOQL row limit"
- After-hours (confirmed genuine) → "Verify whether `<user>` or the integration they represent has a documented reason to operate at this hour"
- Unknown CLIENT_NAME → "Confirm `<client_name>` is in your approved integration catalog; if not, revoke its Connected App access and investigate"
- Error burst → "Review whether `<user>` attempted to access objects or fields they don't have permission to — this may indicate privilege probing"
- Sensitive object queries → "Audit the data accessed and verify it was within the scope of the integration's stated purpose; consider a field-level security review"

**Closing summary** — end with a one-paragraph plain-English summary: who did what, the highest-tier finding, and the single most important action the auditor should take.

For field definitions and example output, see [examples/sample-output.md](examples/sample-output.md).
For sample data to test against, see the CSVs in [examples/](examples/).
