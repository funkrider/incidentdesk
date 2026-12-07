import re
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from incidentdesk.app import create_app
from incidentdesk.db import get_session
from incidentdesk.models import Postmortem
from incidentdesk.postmortems import missing_sections
from tests.conftest import make_incident


def make_postmortem(**fields):
    values = {
        "key": "PM-101",
        "incident": make_incident(key="INC-4708"),
        "title": "Billing service is down",
        "summary": "Billing was unavailable.",
        "impact": "Some requests failed.",
        "root_cause": "A dependency changed.",
        "actions": ["Pin the dependency", "Add an alert"],
        "author": "Incident responder",
        "published_at": datetime(2026, 8, 17, tzinfo=timezone.utc),
    }
    values.update(fields)
    return Postmortem(**values)


def test_missing_sections_accepts_complete_postmortem():
    assert missing_sections(make_postmortem()) == []


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        ({"root_cause": None}, ["root_cause"]),
        ({"root_cause": ""}, ["root_cause"]),
        ({"summary": "", "impact": "", "root_cause": None, "actions": []},
         ["summary", "impact", "root_cause", "actions"]),
    ],
)
def test_missing_sections_reports_empty_required_fields(fields, expected):
    assert missing_sections(make_postmortem(**fields)) == expected


@pytest.mark.xfail(reason="Markdown export endpoint has not been implemented", strict=True)
def test_export_published_postmortem_as_markdown(monkeypatch):
    pm = make_postmortem()
    app = create_app()
    app.dependency_overrides[get_session] = lambda: None
    monkeypatch.setattr("incidentdesk.api.postmortems.get_postmortem", lambda session, key: pm)

    response = TestClient(app).get(f"/postmortems/{pm.key}/export.md")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/markdown")
    document = response.text
    assert re.search(r"(?m)^#\s+" + re.escape(pm.title) + r"\s*$", document)
    positions = [document.index(pm.incident.key)]
    for heading, content in (
        ("Summary", pm.summary),
        ("Impact", pm.impact),
        ("Root cause", pm.root_cause),
        ("Actions", pm.actions[0]),
    ):
        match = re.search(r"(?im)^##\s+" + re.escape(heading) + r"\s*$", document)
        assert match is not None
        positions.extend((match.start(), document.index(content)))
    assert positions == sorted(positions)
    for action in pm.actions:
        assert re.search(r"(?m)^-\s+\[ \]\s+" + re.escape(action) + r"\s*$", document)
