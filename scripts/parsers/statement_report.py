"""
Parse one statement report page (``report.php?report=CandE&statementID=N``).

The page is not well-formed HTML (``<table>`` where ``</table>`` belongs, an
unclosed ``<p>``), so this parser reads it with regular expressions keyed to
the section headings instead of a DOM. It returns:

- ``header``: committee name (or "Person" for independent expenditures),
  committee number, date submitted;
- ``summary``: the city's "Report Summary" rows (Previous Total, This
  Statement, New Total), when the page has one. Independent-expenditure
  reports have none. Two layouts exist: two columns (Contributions,
  Expenditures) and, for candidate committees in matching-fund years, five
  (Total, To Be Matched, Match Qualify Amount, From Candidate, Expenditures);
- ``contributions`` and ``expenditures``: the rows the page lists, with IDs
  and amounts, for row-level reconciliation against the exports.
"""

from __future__ import annotations

import html
import re

_TAG = re.compile(r"<[^>]+>")
_TR = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S | re.I)
_CELL = re.compile(r"<t([dh])[^>]*>(.*?)</t[dh]>", re.S | re.I)


def _text(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(_TAG.sub(" ", s))).strip()


def _num(s: str) -> float | None:
    s = _text(s).replace(",", "").replace("$", "")
    if s in ("", "-"):
        return None
    if s.startswith("(") and s.endswith(")"):
        s = "-" + s[1:-1]
    return float(s)


def _field(page: str, label: str) -> str:
    m = re.search(re.escape(label) + r"\s*(.*?)<br", page, re.S | re.I)
    return _text(m.group(1)) if m else ""


def _section(page: str, title: str) -> str:
    """Text from ``<h3>title</h3>`` to the next ``<h3>`` or the end."""
    m = re.search(rf"<h3>\s*{title}\s*</h3>(.*?)(?=<h3>|</body>|$)", page, re.S | re.I)
    return m.group(1) if m else ""


def _rows(block: str) -> tuple[list[str], list[list[str]]]:
    header, rows = [], []
    for tr in _TR.findall(block):
        cells = _CELL.findall(tr)
        if not cells:
            continue
        if all(kind.lower() == "h" for kind, _ in cells):
            header = [_text(c) for _, c in cells]
        else:
            rows.append([c for _, c in cells])
    return header, rows


SUMMARY_LAYOUTS = {
    2: ["contributions", "expenditures"],
    5: ["contributions", "to_be_matched", "match_qualify", "from_candidate", "expenditures"],
}


def parse(page: str) -> dict:
    out: dict = {
        "committee_name": _field(page, "Name of Committee:") or _field(page, "Person:"),
        "committee_number": _field(page, "Committee ID:"),
        "date_submitted": _field(page, "Date Submitted:"),
        "summary": {},
        "in_kind": None,
        "matching_funds_received": None,
        "contributions": [],
        "expenditures": [],
    }
    summ = re.search(r'id="reportSummary">(.*?)</div>', page, re.S | re.I)
    if summ:
        for tr in _TR.findall(summ.group(1)):
            found = _CELL.findall(tr)
            if any(kind.lower() == "h" for kind, _ in found):
                continue  # header row
            cells = [c for _, c in found]
            if len(cells) < 3:
                continue
            label = _text(cells[0])
            vals = [_num(c) for c in cells[1:]]
            names = SUMMARY_LAYOUTS.get(len(vals))
            if label and names:
                out["summary"][label] = dict(zip(names, vals, strict=True))
    bal = re.search(r'id="balanceReport">(.*?)</div>', page, re.S | re.I)
    if bal:
        for tr in _TR.findall(bal.group(1)):
            cells = [_text(c) for _, c in _CELL.findall(tr)]
            if len(cells) >= 3 and cells[0].startswith("In-Kind"):
                out["in_kind"] = _num(cells[-1])
            if len(cells) >= 3 and cells[0].startswith("Total Matching Funds"):
                out["matching_funds_received"] = _num(cells[-1])
    for kind, id_col, title in (
        ("contributions", "Contribution ID", "Contributions"),
        ("expenditures", "Expenditure ID", "Expenditures"),
    ):
        header, rows = _rows(_section(page, title))
        if not header:
            continue
        ix = {h: i for i, h in enumerate(header)}
        for r in rows:
            if len(r) != len(header):
                continue
            out[kind].append(
                {
                    "id": int(_text(r[ix[id_col]])),
                    "amount": _num(r[ix["Amount"]]),
                    "amends_id": _text(r[ix["Amends ID"]]) or None,
                }
            )
    return out
