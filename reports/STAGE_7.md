# Stage 7: redaction off by default, release candidate 2.0.0

Date: 2026-12-16. Nothing is tagged or published. The stage first stopped at the contract check
(DECISION NEEDED DN1); the owner ruled D5 the same day and the stage was then completed on the same
branch and pull request.

## Owner decisions (REPORTED; recorded in REGISTER.md)

- D4 (2026-12-09): the study that required redaction was voided on 2026-10-02; redaction is opt-in.
- D5 (2026-12-16, closes DN1): Addendum A line 12 fixes the order of steps, not whether redaction is
  active. Nothing under `contracts/` changed.
- v2.0.0 gate (pre-registered 2026-12-10): tag only if Gate 6 on the merged commit, redact=default, passes.
- Gate 6 run 1 on v1.2.2 with redact=off, 2026-12-13: PASS (REPORTED: private evaluation run). Run 2 on
  the 2.0.0 release commit is pending.
- Gate 5 PASS on cc61944 (v1.2.1): REGISTER row corrected.

## The switch (`EDGAR13F_REDACT`)

| Value | Behaviour |
|---|---|
| unset | redaction off: every holdings row is returned (new default) |
| `off` | off |
| `on` | blocklisted rows are dropped before any other processing (the 1.x default behaviour) |
| anything else (`ON`, empty, `1`, ` off`, ...) | error on stderr, exit status 1, nothing on stdout |

- MEASURED (`reports/artifacts/redact_switch_stage7.txt`): the four invalid values tried exit 1 with a one-line stderr message and 0 bytes of stdout; `on`, `off` and unset start and exit 0 when stdin closes.
- The blocklist itself (patterns and CUSIPs) is unchanged (`reports/artifacts/src_diff_stage7.txt`).

## Changes under src/

MEASURED (`reports/artifacts/src_diff_stage7.txt`): 5 files, +36 / -22 lines.

- `blocklist.py`: `redacting()` returns True only for `on`, False for unset or `off`, raises `ValueError` otherwise.
- `server.py`: `main()` validates the switch first; the old refusal of `off` with a fixture dir is removed.
- `sources.py`: `FixtureSource` drops blocklisted rows when redaction is on (fixtures may now hold them).
- `parse.py`: docstring only. `__init__.py`: version 2.0.0.
- Size budget still holds: `python tests/checks/size_budget.py .` prints ok (REASONED from that run; no artifact).

## Tests

MEASURED (`reports/artifacts/pytest_stage7.txt`): 444 passed, 1 skipped (before: 426 passed, 1 skipped).

- Every blocklist invariant test is kept and now runs with `EDGAR13F_REDACT=on` (autouse fixture in
  `tests/invariants/test_blocklist.py`: 89 tests).
- New switch tests: default and `off` return every synthetic blocked row; `on` drops all of them; 19
  invalid values raise and make `server.main()` exit non-zero; the real server process exits non-zero with
  the exact stderr message; caches written under one setting are never read under the other.
- CI guard replaced. The old guard banned naming the switch in tests, tools and workflows. The new one,
  `test_ci_guard_on_path_drops_rows_over_stdio`, starts the real server over stdio on a synthetic fixture
  dir that holds blocked rows and checks that `on` drops all of them while unset and `off` return them;
  `test_ci_guard_can_fail_and_is_run_by_ci` is its planted failure and checks the workflow still runs the file.
- Ruling D5: `test_on_issuer_filter_on_a_blocked_cusip_returns_nothing` (rows blocked by CUSIP alone, issuer
  filter naming them: `ok`, no rows, no `matched_cusips`), with a redaction-off control.
- `tests/unit/test_golden.py`: the v1.0 golden responses are byte-identical with the switch unset and `on`.
- Fixtures: none re-recorded, none changed (REGISTER A50). Two tests were re-pointed at the default rows
  cache without weakening an assertion (A53).
- Not run: the Inspector job locally (it runs in CI), and anything against live sec.gov. The measurement
  tools under `tests/tools/` were not run (A51).

## Other files

- CLAUDE.md rule 2: replaced with the owner's text.
- Version 2.0.0: `pyproject.toml`, `src/edgar13f/__init__.py`, `server.json` (both fields),
  `reports/artifacts/inspector_stage5.json`. README install pins stay at 1.2.2, the last published release (A52).
- README: environment variables, Limits (redaction rewritten, with an upgrade note), Gate 6 line.
- `skills/edgar13f/SKILL.md`: redaction paragraph. `PUBLISHING.md`: state, release step (gate first), version.
- MAP.md: switch rows and flow. `.github/workflows/invariants.yml`: one step renamed, no new step or permission.

## Things the owner may want to know

- REASONED: this is a breaking change for anyone who relied on the 1.x default. Upgrading without setting
  `EDGAR13F_REDACT=on` returns the formerly redacted rows. The README says so; release notes should too.
- REASONED: a deployment that set a value other than `off` (for example `EDGAR13F_REDACT=1`, which 1.x
  treated as on) no longer starts. That is the ruling's "startup error", and it fails closed.
- Proposals P18 (advertise the switch in `server.json`) and P19 (re-record fixtures with redaction off) are
  logged, not done.
- ASSUMED items A46 to A54 in REGISTER.md, trigger "stage gate".
