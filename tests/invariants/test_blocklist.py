"""Blocklist invariants (hard rule 2 as amended by owner ruling D4), proven on synthetic rows.

Redaction is opt-in since v2.0.0: every invariant test here runs with EDGAR13F_REDACT=on
(the autouse fixture below); the switch tests set other values themselves. The synthetic rows
are invented, carry zero values, and exist only to prove redaction.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import anyio
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

import pytest

from edgar13f import blocklist, parse, server, tools
from edgar13f.rules import Filing
from edgar13f.sources import EdgarSource, FixtureSource
from tests.conftest import REPO

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"

# (nameOfIssuer, titleOfClass, cusip) - synthetic; spans the four categories and spellings.
BLOCKED = [
    ("SPDR GOLD TR", "GOLD SHS", "000000001"),
    ("spdr gold trust", "gold shs", "000000002"),
    ("Ishares Gold Tr", "Ishares New", "000000003"),
    ("SPDR GOLD MINISHARES TRUST", "SHS", "000000004"),
    ("abrdn Gold ETF Trust", "PHYSCL GOLD SHS", "000000005"),
    ("SPROTT PHYSICAL GOLD TR", "UNIT", "000000006"),
    ("GOLDMAN SACHS PHYSICAL GOLD ETF", "SHS", "000000007"),
    ("iShares Physical Gold ETC", "USD", "000000008"),
    ("SELECT SECTOR SPDR TR", "ENERGY", "000000009"),
    ("Select Sector Spdr Tr", "sbi int-energy", "000000010"),
    ("VANGUARD WORLD FDS", "ENERGY ETF", "000000011"),
    ("ISHARES TR", "U.S. ENERGY ETF", "000000012"),
    ("SPDR SER TR", "S&P OILGAS EXP", "000000013"),
    ("FIDELITY COVINGTON TRUST", "MSCI ENERGY IDX", "000000014"),
    ("VANECK ETF TRUST", "OIL SVCS ETF", "000000015"),
    ("VANGUARD INDEX FDS", "S&P 500 ETF SHS", "000000016"),
    ("ISHARES TR", "CORE S&P500 ETF", "000000017"),
    ("SPDR S&P 500 ETF TR", "TR UNIT", "000000018"),
    ("INVESCO EXCHANGE TRADED FD T", "S&P500 EQL WGT", "000000019"),
    ("DIREXION SHS ETF TR", "DAILY S&P500 BULL 3X", "000000020"),
    ("PROSHARES TR", "ULTRA S&P500", "000000021"),
    ("SPDR SERIES TRUST", "PORTFOLIO S&P 500", "000000022"),
    ("VANGUARD 500 INDEX FUND", "ADMIRAL", "000000023"),
    ("ISHARES CORE S&P 500 UCITS ETF", "USD ACC", "000000024"),
    ("INVESCO S&P 500 UCITS ETF", "ACC", "000000025"),
    ("SPDR GOLD UCITS COPY", "ACC", "000000026"),
    # CUSIP-only matches (neutral names), incl. lowercase CUSIP.
    ("SYNTHETIC HOLDING A", "COM", "78462F103"),
    ("SYNTHETIC HOLDING B", "COM", "922908363"),
    ("SYNTHETIC HOLDING C", "COM", "81369y506"),
    ("SYNTHETIC HOLDING D", "COM", "78463v107"),
    ("SYNTHETIC HOLDING E", "COM", "464285204"),
]

KEPT = [
    ("APPLE INC", "COM", "037833100"),
    ("BARRICK GOLD CORP", "COM", "067901108"),
    ("GOLDMAN SACHS GROUP INC", "COM", "38141G104"),
    ("CHEVRON CORP NEW", "COM", "166764100"),
    ("EXXON MOBIL CORP", "COM", "30231G102"),
    ("ENERGY TRANSFER L P", "COM UT LTD PTN", "29273V100"),
    ("NEXTERA ENERGY INC", "COM", "65339F101"),
]


@pytest.fixture(autouse=True)
def _redaction_on(_no_network, monkeypatch):
    """Every invariant below is a statement about redaction ON (conftest starts each test unset = off)."""
    monkeypatch.setenv("EDGAR13F_REDACT", "on")


def infotable_xml(rows) -> bytes:
    items = "".join(
        f"<infoTable><nameOfIssuer>{n.replace('&', '&amp;')}</nameOfIssuer>"
        f"<titleOfClass>{t.replace('&', '&amp;')}</titleOfClass><cusip>{c}</cusip><value>0</value>"
        "<shrsOrPrnAmt><sshPrnamt>0</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt>"
        "<investmentDiscretion>SOLE</investmentDiscretion><votingAuthority><Sole>0</Sole>"
        "<Shared>0</Shared><None>0</None></votingAuthority></infoTable>"
        for n, t, c in rows
    )
    return ('<?xml version="1.0"?><informationTable xmlns="http://www.sec.gov/edgar/document/thirteenf/'
            f'informationtable">{items}</informationTable>').encode()


def survivors(parsed: list[dict]) -> list[str]:
    """Synthetic blocked CUSIPs that survived parsing (independent of blocklist.py)."""
    blocked = {c.upper() for _, _, c in BLOCKED}
    return [r["cusip"] for r in parsed if r["cusip"].upper() in blocked]


def test_parse_drops_every_synthetic_blocked_row_and_keeps_benign():
    parsed = parse.parse_infotable(infotable_xml(BLOCKED + KEPT), "0000000000-00-000000")
    assert survivors(parsed) == []
    assert sorted(r["cusip"] for r in parsed) == sorted(c for _, _, c in KEPT)


@pytest.mark.parametrize("row", BLOCKED, ids=[c for _, _, c in BLOCKED])
def test_each_blocked_row_matches(row):
    assert blocklist.is_blocked(*row)


def test_planted_failure_disabled_blocklist_is_detected(monkeypatch):
    monkeypatch.setattr(blocklist, "is_blocked", lambda *a: False)
    parsed = parse.parse_infotable(infotable_xml(BLOCKED), "0000000000-00-000000")
    assert len(survivors(parsed)) == len(BLOCKED)  # the check can fail


class _FakeClient:
    def __init__(self, files):
        self.files, self.stored = files, []

    def get(self, url, store=True, fetched_after=None):
        if store:
            self.stored.append(url)
        return self.files.get(url.rsplit("/", 1)[-1])


def test_edgar_source_caches_only_redacted_rows(tmp_path):
    index = {"directory": {"item": [{"name": "primary_doc.xml"}, {"name": "infotable.xml"}]}}
    client = _FakeClient({"index.json": json.dumps(index).encode(),
                          "infotable.xml": infotable_xml(BLOCKED + KEPT)})
    src = EdgarSource(client, tmp_path)
    f = Filing(cik="1", accession_number="0000000001-25-000001", form_type="13F-HR",
               filing_date="2025-02-14", period_of_report="2024-12-31", primary_doc="primary_doc.xml")
    rows = src.rows(f)
    assert survivors(rows) == [] and len(rows) == len(KEPT)
    assert not any(u.endswith("infotable.xml") for u in client.stored)  # raw table never cached
    cached = json.loads((tmp_path / "rows" / "0000000001-25-000001.json").read_text())
    assert survivors(cached) == [] and len(cached) == len(KEPT)


def _fixture_row_files():
    return sorted(FIXTURES.glob("**/rows/*.json"))  # recorded and synthetic


# Since ruling D4 fixtures MAY contain blocklisted rows; the recorded ones were not re-recorded and
# still hold none. These two tests pin that fact: it is why the v1.0 golden responses are the same
# with redaction on, off and unset (tests/unit/test_golden.py).
def test_fixtures_contain_no_blocklisted_rows():
    files = _fixture_row_files()
    assert files, "no fixtures found"
    hits = 0
    for path in files:
        for r in json.loads(path.read_text()):
            hits += blocklist.is_blocked(r["name_of_issuer"], r["title_of_class"], r["cusip"])
    assert hits == 0, f"{hits} blocklisted fixture rows"  # count only; never print rows


def test_fixtures_contain_no_blocked_cusip_anywhere():
    for path in FIXTURES.rglob("*.json"):
        text = path.read_text().upper()
        assert not any(c in text for c in blocklist.BLOCKED_CUSIPS), path.name


def test_infotable_shadowed_by_edgar_index_xml_is_read_from_submission_text(tmp_path):
    """A filer's table named index.xml is served by EDGAR as a directory listing; the rows
    come from the full submission .txt instead, still redacted, and the .txt is never cached."""
    index = {"directory": {"item": [{"name": "primary_doc.xml"}, {"name": "index.xml"}]}}
    listing = b'<?xml version="1.0"?><directory><name>/Archives/edgar/data</name></directory>'
    txt = (b"<SEC-DOCUMENT>\n<DOCUMENT>\n<TYPE>13F-HR\n<FILENAME>primary_doc.xml\n<TEXT>\n<XML>\n"
           b'<?xml version="1.0"?><edgarSubmission/>\n</XML>\n</TEXT>\n</DOCUMENT>\n<DOCUMENT>\n'
           b"<TYPE>INFORMATION TABLE\n<FILENAME>index.xml\n<TEXT>\n<XML>\n" + infotable_xml(BLOCKED + KEPT)
           + b"\n</XML>\n</TEXT>\n</DOCUMENT>\n</SEC-DOCUMENT>\n")
    acc = "0000000001-25-000002"
    client = _FakeClient({"index.json": json.dumps(index).encode(), "index.xml": listing, f"{acc}.txt": txt})
    f = Filing(cik="1", accession_number=acc, form_type="13F-HR", filing_date="2025-02-14",
               period_of_report="2024-12-31", primary_doc="xslForm13F_X02/primary_doc.xml")
    rows = EdgarSource(client, tmp_path).rows(f)
    assert survivors(rows) == [] and sorted(r["cusip"] for r in rows) == sorted(c for _, _, c in KEPT)
    assert not any(u.endswith((".txt", "index.xml")) for u in client.stored)


def test_submission_text_not_fetched_when_infotable_found(tmp_path):
    index = {"directory": {"item": [{"name": "primary_doc.xml"}, {"name": "infotable.xml"}]}}
    client = _FakeClient({"index.json": json.dumps(index).encode(), "infotable.xml": infotable_xml(KEPT)})
    fetched = []
    get = client.get
    client.get = lambda url, **kw: fetched.append(url) or get(url, **kw)
    f = Filing(cik="1", accession_number="0000000001-25-000003", form_type="13F-HR",
               filing_date="2025-02-14", period_of_report="2024-12-31", primary_doc="primary_doc.xml")
    assert len(EdgarSource(client, tmp_path).rows(f)) == len(KEPT)
    assert not any(u.endswith(".txt") for u in fetched)


# ---------------------------------------------------------------- the EDGAR13F_REDACT switch (ruling D4, v2.0.0)
# OFF by default. Exactly "on" redacts; unset or exactly "off" does not; any other value is an
# error (the server exits at startup). Synthetic rows only; only counts are asserted.

ACC = "0000000001-25-000009"
FILING = Filing(cik="1", accession_number=ACC, form_type="13F-HR", filing_date="2025-02-14",
                period_of_report="2024-12-31", primary_doc="primary_doc.xml")
INVALID = ["", "ON", "On", "OFF", "Off", " on", "on ", " off", "off ", "0", "1", "true", "false", "yes", "no",
           "enabled", "disabled", "of", "o"]


class _Synthetic:
    """Serves one synthetic filing; records every URL asked for."""

    def __init__(self):
        index = {"directory": {"item": [{"name": "primary_doc.xml"}, {"name": "infotable.xml"}]}}
        self.files = {"index.json": json.dumps(index).encode(), "infotable.xml": infotable_xml(BLOCKED + KEPT)}
        self.asked: list[str] = []

    def get(self, url, store=True, fetched_after=None):
        self.asked.append(url)
        return self.files.get(url.rsplit("/", 1)[-1])


def _set(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("EDGAR13F_REDACT", raising=False)
    else:
        monkeypatch.setenv("EDGAR13F_REDACT", value)


@pytest.mark.parametrize("value", [None, "off"], ids=repr)
def test_default_and_off_return_every_synthetic_row_in_a_separate_cache(monkeypatch, tmp_path, value):
    _set(monkeypatch, value)
    assert blocklist.redacting() is False
    rows = EdgarSource(_Synthetic(), tmp_path).rows(FILING)
    assert len(survivors(rows)) == len(BLOCKED) and len(rows) == len(BLOCKED) + len(KEPT)
    assert (tmp_path / "rows-unredacted" / f"{ACC}.json").exists() and not (tmp_path / "rows").exists()


def test_on_drops_every_synthetic_blocked_row(monkeypatch, tmp_path):
    _set(monkeypatch, "on")
    assert blocklist.redacting() is True
    rows = EdgarSource(_Synthetic(), tmp_path).rows(FILING)
    assert survivors(rows) == [] and len(rows) == len(KEPT)
    assert (tmp_path / "rows" / f"{ACC}.json").exists() and not (tmp_path / "rows-unredacted").exists()


@pytest.mark.parametrize("value", INVALID, ids=repr)
def test_any_other_value_is_an_error(monkeypatch, tmp_path, value):
    _set(monkeypatch, value)
    with pytest.raises(ValueError, match="EDGAR13F_REDACT"):
        blocklist.redacting()
    with pytest.raises(ValueError):
        EdgarSource(_Synthetic(), tmp_path)
    with pytest.raises(ValueError):
        FixtureSource(tmp_path)
    with pytest.raises(SystemExit) as exit_:
        server.main()
    assert exit_.value.code not in (0, None) and "EDGAR13F_REDACT" in str(exit_.value.code)
    assert not (tmp_path / "rows").exists() and not (tmp_path / "rows-unredacted").exists()


@pytest.mark.parametrize("first,then", [("off", "on"), (None, "on"), ("on", None), ("on", "off")], ids=repr)
def test_cache_written_under_one_setting_is_never_read_under_the_other(monkeypatch, tmp_path, first, then):
    _set(monkeypatch, first)
    EdgarSource(_Synthetic(), tmp_path).rows(FILING)
    _set(monkeypatch, then)
    client = _Synthetic()
    rows = EdgarSource(client, tmp_path).rows(FILING)
    assert len(survivors(rows)) == (0 if then == "on" else len(BLOCKED))
    assert any(u.endswith("infotable.xml") for u in client.asked)  # read again, not taken from the other cache


def test_parse_default_redacts_whatever_the_switch(monkeypatch):
    _set(monkeypatch, "off")
    xml = infotable_xml(BLOCKED + KEPT)
    assert survivors(parse.parse_infotable(xml, ACC)) == []
    assert len(survivors(parse.parse_infotable(xml, ACC, redact=False))) == len(BLOCKED)


def test_planted_failure_switch_ignored_is_detected(monkeypatch, tmp_path):
    _set(monkeypatch, "on")
    monkeypatch.setattr(blocklist, "redacting", lambda: False)  # an "on" that does nothing
    rows = EdgarSource(_Synthetic(), tmp_path).rows(FILING)
    assert len(survivors(rows)) == len(BLOCKED)  # test_on_drops_... would fail


# Fixtures may now hold blocklisted rows (ruling D4). This synthetic fixture dir is written to
# tmp_path at test time (nothing is committed) and served by FixtureSource / the real stdio server.

def _blocked_fixture_dir(root: Path) -> Path:
    rows = parse.parse_infotable(infotable_xml(BLOCKED + KEPT), ACC, redact=False)
    (root / "1" / "rows").mkdir(parents=True)
    filing = {**FILING.to_json(), "filing_manager_name": "SYNTHETIC MANAGER"}
    (root / "1" / "filings.json").write_text(json.dumps({"cik": "1", "filings": [filing]}))
    (root / "1" / "rows" / f"{ACC}.json").write_text(json.dumps(rows))
    return root


@pytest.mark.parametrize("value,blocked", [(None, len(BLOCKED)), ("off", len(BLOCKED)), ("on", 0)], ids=repr)
def test_fixture_source_follows_the_switch(monkeypatch, tmp_path, value, blocked):
    _set(monkeypatch, value)
    out = tools.call(FixtureSource(_blocked_fixture_dir(tmp_path)), "get_holdings_as_of", HOLD)
    assert out["status"] == "ok" and len(survivors(out["holdings"])) == blocked
    assert len(out["holdings"]) == blocked + len(KEPT)


def _server_env(tmp_path, value) -> dict:
    env = {k: v for k, v in os.environ.items() if k not in ("EDGAR13F_REDACT", "SEC_USER_AGENT", "EDGAR13F_AGENT_MODE")}
    env.update(EDGAR13F_FIXTURE_DIR=str(tmp_path / "fx"), EDGAR13F_CACHE_DIR=str(tmp_path / "cache"))
    if value is not None:
        env["EDGAR13F_REDACT"] = value
    return env


async def _stdio_holdings(env, arguments):
    params = StdioServerParameters(command=sys.executable, args=["-m", "edgar13f.server"], env=env)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            return json.loads((await session.call_tool("get_holdings_as_of", arguments)).content[0].text)


# The CI guard (replaces the v1 ban on naming the switch in tests): the real server process, started
# the way a client starts it, must drop every blocked row when EDGAR13F_REDACT=on and only then.
@pytest.mark.parametrize("value,blocked", [("on", 0), (None, len(BLOCKED)), ("off", len(BLOCKED))], ids=repr)
def test_ci_guard_on_path_drops_rows_over_stdio(tmp_path, value, blocked):
    _blocked_fixture_dir(tmp_path / "fx")
    out = anyio.run(_stdio_holdings, _server_env(tmp_path, value), HOLD)
    assert out["status"] == "ok" and len(survivors(out["holdings"])) == blocked
    assert len(out["holdings"]) == blocked + len(KEPT)


def test_ci_guard_can_fail_and_is_run_by_ci(monkeypatch, tmp_path):
    monkeypatch.setattr(blocklist, "is_blocked", lambda *a: False)  # a blocklist that drops nothing
    out = tools.call(FixtureSource(_blocked_fixture_dir(tmp_path)), "get_holdings_as_of", HOLD)
    assert len(survivors(out["holdings"])) == len(BLOCKED)  # the "on" assertion above would fail
    workflow = (REPO / ".github" / "workflows" / "invariants.yml").read_text()
    assert "python -m pytest -q tests/invariants/test_blocklist.py" in workflow


@pytest.mark.parametrize("value", ["ON", "", "1", " off"], ids=repr)
def test_server_process_exits_non_zero_with_a_clear_stderr_message_on_an_invalid_value(tmp_path, value):
    _blocked_fixture_dir(tmp_path / "fx")
    done = subprocess.run([sys.executable, "-m", "edgar13f.server"], env=_server_env(tmp_path, value),
                          stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
    assert done.returncode != 0 and done.stdout == ""
    assert done.stderr.strip() == f'edgar13f: EDGAR13F_REDACT must be "on" or "off" (unset means off), not {value!r}'


# Stage 4 (Addendum A) and ruling D5: with redaction on it comes before every filter; find_manager
# returns entity names unfiltered (ruling N1). Synthetic rows and invented entities only.

class _SyntheticManager:
    """get_holdings_as_of over the synthetic filing above, rows read through EdgarSource."""

    def __init__(self, tmp_path):
        self.edgar = EdgarSource(_Synthetic(), tmp_path)

    def filings(self, cik, as_of, periods=None):
        return [FILING]

    def rows(self, f):
        return self.edgar.rows(f)


HOLD = {"cik": "1", "period": "2024-12-31", "as_of": "2025-08-27"}


@pytest.mark.parametrize("extra", [{"issuer": "gold"}, {"issuer": "S&P 500"}, {"issuer": "ENERGY"}, {"issuer": "tr"},
                                   {"max_positions": 200}, {"issuer": "spdr", "max_positions": 1}])
def test_new_filters_never_see_redacted_rows(tmp_path, extra):
    out = tools.call(_SyntheticManager(tmp_path), "get_holdings_as_of", {**HOLD, **extra})
    assert out["status"] == "ok" and survivors(out["holdings"]) == []
    assert survivors([{"cusip": c} for c in out.get("matched_cusips", [])]) == []
    if "max_positions" in extra and "issuer" not in extra:
        assert out["total_positions"] == len(KEPT)


def test_on_issuer_filter_on_a_blocked_cusip_returns_nothing(tmp_path):
    """Ruling D5 (Addendum A line 12: redaction before any filter). The five "SYNTHETIC HOLDING" rows
    have neutral names and are blocked by CUSIP alone; an issuer filter that names them finds nothing."""
    by_cusip = [c for n, _, c in BLOCKED if n.startswith("SYNTHETIC HOLDING")]
    assert len(by_cusip) == 5 and not any(blocklist.is_blocked(n, t, None) for n, t, c in BLOCKED if c in by_cusip)
    for extra in ({}, {"cusip": by_cusip}, {"max_positions": 5}):
        out = tools.call(_SyntheticManager(tmp_path), "get_holdings_as_of", {**HOLD, "issuer": "synthetic holding", **extra})
        assert out["status"] == "ok" and out["holdings"] == [] and out["matched_cusips"] == []


def test_the_same_issuer_filter_finds_them_with_redaction_off(monkeypatch, tmp_path):
    _set(monkeypatch, None)  # default: shows the D5 test above can fail
    out = tools.call(_SyntheticManager(tmp_path), "get_holdings_as_of", {**HOLD, "issuer": "synthetic holding"})
    assert len(out["holdings"]) == 5 and len(survivors(out["holdings"])) == 5


def test_agent_mode_never_sees_redacted_rows(tmp_path, monkeypatch):
    monkeypatch.setenv("EDGAR13F_AGENT_MODE", "on")
    out = tools.call(_SyntheticManager(tmp_path), "get_holdings_as_of", HOLD)
    assert out["auto_limited"] is True and survivors(out["holdings"]) == [] and out["total_positions"] == len(KEPT)


def test_issuer_filter_would_see_them_with_the_switch_off(monkeypatch, tmp_path):
    _set(monkeypatch, "off")  # synthetic rows only: shows the test above can fail
    out = tools.call(_SyntheticManager(tmp_path), "get_holdings_as_of", {**HOLD, "issuer": "gold"})
    assert len(survivors(out["holdings"])) > 0


class _Entities:
    """find_manager directory of invented entities named like the synthetic blocked rows."""

    def __init__(self):
        names = [n for n, _, _ in BLOCKED[:26]] + [n for n, _, _ in KEPT]
        self.entities = {str(i + 1): n.upper() for i, n in enumerate(names)}

    def search(self, name):
        return {c: (n,) for c, n in self.entities.items() if name.upper() in n}

    def first_13f(self, as_of):
        return {c: "2001-01-02" for c in self.entities}

    def current_name(self, cik):
        return self.entities[cik]


class _EntitySource:
    directory = _Entities()


def _found(name):
    out = tools.call(_EntitySource(), "find_manager", {"name": name, "limit": 20})
    return [c["entity_name"] for c in out["candidates"]]


# Ruling N1 (2026-10-02): find_manager returns entity names unfiltered; rule 2 covers holdings
# rows, their values and prices. Names that by themselves match the list are still returned.
NAMED = {"SPDR GOLD TR", "SPDR GOLD TRUST", "ISHARES GOLD TR", "SPDR GOLD MINISHARES TRUST", "ABRDN GOLD ETF TRUST",
         "SPROTT PHYSICAL GOLD TR", "GOLDMAN SACHS PHYSICAL GOLD ETF", "ISHARES PHYSICAL GOLD ETC",
         "SPDR S&P 500 ETF TR", "VANGUARD 500 INDEX FUND", "ISHARES CORE S&P 500 UCITS ETF",
         "INVESCO S&P 500 UCITS ETF", "SPDR GOLD UCITS COPY"}


def test_find_manager_returns_entities_named_like_blocked_instruments():
    assert all(blocklist.is_blocked(n, None, None) for n in NAMED)  # each name matches the list
    found = set(_found("GOLD")) | set(_found("S&P 500")) | set(_found("500 INDEX"))
    assert NAMED <= found
    assert {"BARRICK GOLD CORP", "GOLDMAN SACHS GROUP INC"} <= set(_found("GOLD"))


def test_find_manager_answers_the_same_whatever_the_blocklist(monkeypatch):
    before = _found("GOLD")
    monkeypatch.setattr(blocklist, "is_blocked", lambda *a: True)
    assert _found("GOLD") == before
