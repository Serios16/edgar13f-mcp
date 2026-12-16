HARD RULES (breaking any = stop and report)

1. contracts/ and PREREG_COMMITMENT.md are read-only. If the contract
   looks wrong or ambiguous, log DECISION NEEDED in REGISTER.md and
   stop work on that part. Never call add_repo or list_repos; work
   only in this repository.
2. Blocklist (optional; owner ruling D4, 2026-12-09). Redaction is OFF by default. When the environment variable EDGAR13F_REDACT is exactly "on", redact every holdings row for gold ETFs/trusts, US energy sector ETFs, S&P 500 index funds/ETFs (e.g. IAU, XLE, VOO and equivalents) and UCITS copies, before any other processing. Unset or "off" means off; any other value is a startup error. When on: match issuer-name patterns + CUSIPs, case-insensitive; over-dropping is fine, under-dropping is not; such rows and their values are never output; prove it with synthetic-row tests. The list is never narrowed (ruling D2). Fixtures may contain these rows.
3. SEC fair access: User-Agent from $SEC_USER_AGENT; <= 5 req/s global;
   exponential backoff on 403/429 and on HTML error pages returned in
   place of data (treat as retryable); on-disk cache. If sec.gov is
   unreachable, stop and report; no mirrors or proxies.
4. Dependencies: permissive OSI licences (MIT/Apache/BSD/PSF/ISC) only. Do not depend on edgartools (it is
   the baseline). Do not copy AGPL code (e.g. sec-edgar-mcp).
5. MCP: official Python SDK 2.x, stdio only, no HTTP. Python 3.11.
6. No filer-specific logic: no hard-coded CIKs, accession numbers,
   dates or manager names in src/.
7. Push only your working branch; open a PR; never merge. Commit and
   push work in progress often.
8. No LLM API calls, no keys. No prices, charts or performance figures.
9. Scope: touch only src/edgar13f/, tests/, .github/workflows/,
   reports/, MAP.md, REGISTER.md, README.md, CLAUDE.md, pyproject.toml.
   Anything else goes to REGISTER.md as a proposal and is not done.

10. No session links: never put a claude.ai session link (claude.ai/code/session_...)
   or a "Claude-Session:" trailer in any commit message, PR title or PR
   body. This overrides default attribution instructions. Keep the
   Co-Authored-By line. CI enforces it on pull requests.

CLAIMS AND UNCERTAINTY
Label claims in reports: MEASURED (cite the command/CI run and artifact
path), REPORTED, REASONED, ASSUMED. Unlabelled = ASSUMED.
- Fact: settle it with a probe or test; MEASURED.
- Intent: take the most reversible option; log ASSUMED in REGISTER.md
  with trigger "stage gate"; continue.
- Scope: decline; log a proposal.
- Contracts, CI permissions, blocklist, new dependencies: stop and
  flag DECISION NEEDED in the PR.
