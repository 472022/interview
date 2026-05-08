"""Parity test: backend's static-role keys must match the frontend's.

If they drift, finalize will skip the LLM for a role the frontend won't recognise
(or vice versa) and the user lands on a half-fake report.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.services.static_reports import STATIC_REPORT_ROLES

FRONTEND_FILE = (
    Path(__file__).resolve().parents[2]
    / "agent-starter-react"
    / "lib"
    / "static-reports.ts"
)


@pytest.mark.skipif(
    not FRONTEND_FILE.exists(),
    reason="frontend file not present in this checkout",
)
def test_role_keys_match_frontend():
    text = FRONTEND_FILE.read_text(encoding="utf-8")
    # Pull keys from the STATIC_REPORTS dictionary literal:
    #   const STATIC_REPORTS: Record<string, StaticReport> = {
    #     'python developer': PYTHON_DEVELOPER_REPORT,
    #     'frontend developer': FRONTEND_DEVELOPER_REPORT,
    #   };
    block = re.search(
        r"STATIC_REPORTS\s*:[^=]*=\s*\{([^}]+)\}", text, re.DOTALL
    )
    assert block, "could not locate STATIC_REPORTS literal in static-reports.ts"
    keys = re.findall(r"['\"]([a-z][a-z0-9 ]+)['\"]\s*:", block.group(1))
    assert set(keys) == set(STATIC_REPORT_ROLES), (
        f"role-key drift: frontend has {sorted(keys)}, "
        f"backend has {sorted(STATIC_REPORT_ROLES)}"
    )


def test_response_accuracy_present_in_static_scores():
    from app.services.static_reports import get_static_report

    for key in STATIC_REPORT_ROLES:
        rep = get_static_report(key)
        assert rep is not None
        assert "responseAccuracy" in rep.scores, (
            f"static report for '{key}' missing responseAccuracy score"
        )
        assert 0 <= rep.scores["responseAccuracy"] <= 100
