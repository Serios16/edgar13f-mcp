# Stage 7: redaction off by default (ruling D4) - STOPPED at the contract check

Date: 2026-12-16. Status: **stopped, DECISION NEEDED (REGISTER DN1)**. No release candidate was built.

## Why it stopped

Brief task 6: "contracts/ stays read-only. If the contract mentions redaction, stop and log DECISION NEEDED."

- MEASURED: the contract mentions redaction once. `contracts/CONTRACTS_ADDENDUM_A.md` line 12:
  "Redaction (CLAUDE.md rule 2) is applied before any filter." Command:
  `grep -n -i "redact\|blocklist\|blocked\|rule 2" contracts/*` (one hit).
- MEASURED: `contracts/CONTRACTS.md`, `contracts/tools.schema.json` and `contracts/PREREG_COMMITMENT.md`
  have no hit for the same command.
- REASONED: the sentence refers to CLAUDE.md rule 2 by name, so replacing rule 2 with the D4 text changes
  the contract's meaning by reference. With redaction off by default the sentence is either vacuous in the
  default mode (reading a) or needs an owner amendment (reading b). Both are owner calls (hard rule 1).

## What was done

- REGISTER.md: DN1 opened; ruling D4 recorded (dated 2026-12-09, not implemented); the v2.0.0 gate
  pre-registration recorded (2026-12-10); the gate-5 row corrected to "Gate 5 PASS on cc61944 (v1.2.1)"
  (REPORTED by the owner).
- This report.

## What was not done (all of it waits for DN1)

- `src/`: no change; redaction is still ON unless `EDGAR13F_REDACT` is exactly `off`.
- Tests and CI: no change; no fixture re-recorded.
- Version strings stay 1.2.2 (`pyproject.toml`, `__version__`, `server.json`).
- README (Limits, Gate 6 line), `skills/edgar13f/SKILL.md`, `PUBLISHING.md`, MAP.md: no change.
- CLAUDE.md rule 2: not replaced, because it is the text the contract sentence points at.

## To resume

Answer DN1 with (a) or (b). Under (a) nothing under `contracts/` changes and the rest of the brief can
be done as written.
