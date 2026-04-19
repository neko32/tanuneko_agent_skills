from __future__ import annotations

import os
from datetime import UTC, datetime
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
import requests

from skills.mttr.mttr import (
    HttpPagerDutyClient,
    PagerDutyClient,
    calculate_mttr,
    fetch_resolved_incidents,
    filter_incidents,
    format_duration,
    load_api_key,
    run,
)

# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------

SINCE = datetime(2026, 3, 19, 0, 0, 0, tzinfo=UTC)
UNTIL = datetime(2026, 4, 18, 23, 59, 59, tzinfo=UTC)


def make_incident(
    incident_id: str,
    created_at: str,
    resolved_at: str,
    status: str = "resolved",
) -> dict[str, Any]:
    return {
        "id": incident_id,
        "status": status,
        "created_at": created_at,
        "last_status_change_at": resolved_at,
    }


class StubPagerDutyClient(PagerDutyClient):
    def __init__(self, pages: list[dict[str, Any]]) -> None:
        self._pages = pages
        self._call_count = 0

    def get_incidents(self, since: str, until: str, offset: int, limit: int) -> dict[str, Any]:
        page = self._pages[self._call_count]
        self._call_count += 1
        return page


# ---------------------------------------------------------------------------
# calculate_mttr
# ---------------------------------------------------------------------------


class TestCalculateMttr:
    def test_returns_none_for_empty_list(self) -> None:
        assert calculate_mttr([]) is None

    def test_single_incident_one_hour(self) -> None:
        incidents = [
            make_incident(
                "I1",
                "2026-04-01T10:00:00Z",
                "2026-04-01T11:00:00Z",
            )
        ]
        result = calculate_mttr(incidents)
        assert result == pytest.approx(3600.0)

    def test_average_of_two_incidents(self) -> None:
        incidents = [
            make_incident("I1", "2026-04-01T10:00:00Z", "2026-04-01T10:30:00Z"),  # 1800s
            make_incident("I2", "2026-04-01T12:00:00Z", "2026-04-01T13:00:00Z"),  # 3600s
        ]
        result = calculate_mttr(incidents)
        assert result == pytest.approx(2700.0)

    def test_skips_incident_with_missing_created_at(self) -> None:
        incidents: list[dict[str, Any]] = [
            {
                "id": "I1",
                "status": "resolved",
                "created_at": None,
                "last_status_change_at": "2026-04-01T11:00:00Z",
            },
            make_incident("I2", "2026-04-01T12:00:00Z", "2026-04-01T13:00:00Z"),
        ]
        result = calculate_mttr(incidents)
        assert result == pytest.approx(3600.0)

    def test_skips_incident_with_missing_resolved_at(self) -> None:
        incidents: list[dict[str, Any]] = [
            {
                "id": "I1",
                "status": "resolved",
                "created_at": "2026-04-01T10:00:00Z",
                "last_status_change_at": None,
            },
            make_incident("I2", "2026-04-01T12:00:00Z", "2026-04-01T13:30:00Z"),
        ]
        result = calculate_mttr(incidents)
        assert result == pytest.approx(5400.0)

    def test_returns_none_when_all_incidents_missing_fields(self) -> None:
        incidents: list[dict[str, Any]] = [
            {"id": "I1", "status": "resolved", "created_at": None, "last_status_change_at": None},
        ]
        assert calculate_mttr(incidents) is None

    def test_skips_negative_duration(self) -> None:
        incidents = [
            make_incident("I1", "2026-04-01T12:00:00Z", "2026-04-01T10:00:00Z"),  # negative
            make_incident("I2", "2026-04-01T10:00:00Z", "2026-04-01T11:00:00Z"),  # 3600s
        ]
        result = calculate_mttr(incidents)
        assert result == pytest.approx(3600.0)

    def test_zero_duration_incident(self) -> None:
        incidents = [
            make_incident("I1", "2026-04-01T10:00:00Z", "2026-04-01T10:00:00Z"),
        ]
        result = calculate_mttr(incidents)
        assert result == pytest.approx(0.0)


# ---------------------------------------------------------------------------
# format_duration
# ---------------------------------------------------------------------------


class TestFormatDuration:
    def test_seconds_only(self) -> None:
        assert format_duration(45.0) == "45s"

    def test_minutes_and_seconds(self) -> None:
        assert format_duration(125.0) == "2m 5s"

    def test_hours_minutes_seconds(self) -> None:
        assert format_duration(3723.0) == "1h 2m 3s"

    def test_exactly_one_hour(self) -> None:
        assert format_duration(3600.0) == "1h 0m 0s"

    def test_zero_seconds(self) -> None:
        assert format_duration(0.0) == "0s"


# ---------------------------------------------------------------------------
# fetch_resolved_incidents
# ---------------------------------------------------------------------------


class TestFetchResolvedIncidents:
    def test_single_page_all_resolved(self) -> None:
        incidents = [
            make_incident("I1", "2026-04-01T10:00:00Z", "2026-04-01T11:00:00Z"),
            make_incident("I2", "2026-04-02T10:00:00Z", "2026-04-02T12:00:00Z"),
        ]
        client = StubPagerDutyClient([{"incidents": incidents, "more": False}])
        result = fetch_resolved_incidents(client, SINCE, UNTIL)
        assert len(result) == 2

    def test_filters_out_non_resolved(self) -> None:
        incidents = [
            make_incident("I1", "2026-04-01T10:00:00Z", "2026-04-01T11:00:00Z", "resolved"),
            make_incident("I2", "2026-04-01T10:00:00Z", "2026-04-01T11:00:00Z", "triggered"),
            make_incident("I3", "2026-04-01T10:00:00Z", "2026-04-01T11:00:00Z", "acknowledged"),
        ]
        client = StubPagerDutyClient([{"incidents": incidents, "more": False}])
        result = fetch_resolved_incidents(client, SINCE, UNTIL)
        assert len(result) == 1
        assert result[0]["id"] == "I1"

    def test_paginates_across_multiple_pages(self) -> None:
        page1 = {
            "incidents": [make_incident("I1", "2026-04-01T10:00:00Z", "2026-04-01T11:00:00Z")],
            "more": True,
        }
        page2 = {
            "incidents": [make_incident("I2", "2026-04-02T10:00:00Z", "2026-04-02T11:00:00Z")],
            "more": False,
        }
        client = StubPagerDutyClient([page1, page2])
        result = fetch_resolved_incidents(client, SINCE, UNTIL)
        assert len(result) == 2

    def test_empty_response(self) -> None:
        client = StubPagerDutyClient([{"incidents": [], "more": False}])
        result = fetch_resolved_incidents(client, SINCE, UNTIL)
        assert result == []


# ---------------------------------------------------------------------------
# filter_incidents
# ---------------------------------------------------------------------------


class TestFilterIncidents:
    def _make(self, title: str, service: str, status: str = "resolved") -> dict[str, Any]:
        return {
            "id": title,
            "status": status,
            "title": title,
            "service": {"summary": service},
            "created_at": "2026-04-01T10:00:00Z",
            "last_status_change_at": "2026-04-01T11:00:00Z",
        }

    def test_matches_by_title(self) -> None:
        incidents = [
            self._make("nekoxsrvx1 cronjob failed", "some-service"),
            self._make("disk full on web01", "some-service"),
        ]
        result = filter_incidents(incidents, "nekoxsrvx1 cronjob")
        assert len(result) == 1
        assert result[0]["title"] == "nekoxsrvx1 cronjob failed"

    def test_matches_by_service_name(self) -> None:
        incidents = [
            self._make("alert", "nekoxsrvx1-cronjob"),
            self._make("alert", "web-service"),
        ]
        result = filter_incidents(incidents, "nekoxsrvx1")
        assert len(result) == 1
        assert result[0]["service"]["summary"] == "nekoxsrvx1-cronjob"

    def test_case_insensitive(self) -> None:
        incidents = [self._make("NEKOXSRVX1 Alert", "SomeService")]
        result = filter_incidents(incidents, "nekoxsrvx1")
        assert len(result) == 1

    def test_returns_empty_when_no_match(self) -> None:
        incidents = [self._make("disk full", "web-service")]
        result = filter_incidents(incidents, "nekoxsrvx1")
        assert result == []

    def test_returns_all_when_keyword_empty(self) -> None:
        incidents = [
            self._make("incident A", "service-a"),
            self._make("incident B", "service-b"),
        ]
        result = filter_incidents(incidents, "")
        assert len(result) == 2

    def test_handles_missing_service_field(self) -> None:
        incident: dict[str, Any] = {
            "id": "I1",
            "status": "resolved",
            "title": "nekoxsrvx1 alert",
            "service": None,
            "created_at": "2026-04-01T10:00:00Z",
            "last_status_change_at": "2026-04-01T11:00:00Z",
        }
        result = filter_incidents([incident], "nekoxsrvx1")
        assert len(result) == 1


# ---------------------------------------------------------------------------
# load_api_key
# ---------------------------------------------------------------------------


class TestLoadApiKey:
    def test_loads_key_from_file(self, tmp_path: Any) -> None:
        key_dir = tmp_path / "pagerduty"
        key_dir.mkdir(parents=True)
        key_file = key_dir / "PAGERDUTY_API_KEY"
        key_file.write_text("test-api-key-12345\n")

        with patch.dict(os.environ, {"NEKOKAN_CONF_DIR": str(tmp_path)}):
            key = load_api_key()
        assert key == "test-api-key-12345"

    def test_strips_whitespace(self, tmp_path: Any) -> None:
        key_dir = tmp_path / "pagerduty"
        key_dir.mkdir(parents=True)
        (key_dir / "PAGERDUTY_API_KEY").write_text("  mykey  \n")

        with patch.dict(os.environ, {"NEKOKAN_CONF_DIR": str(tmp_path)}):
            key = load_api_key()
        assert key == "mykey"

    def test_raises_when_env_var_missing(self) -> None:
        env = {k: v for k, v in os.environ.items() if k != "NEKOKAN_CONF_DIR"}
        with patch.dict(os.environ, env, clear=True):
            with pytest.raises(RuntimeError, match="NEKOKAN_CONF_DIR"):
                load_api_key()

    def test_raises_when_file_missing(self, tmp_path: Any) -> None:
        with patch.dict(os.environ, {"NEKOKAN_CONF_DIR": str(tmp_path)}):
            with pytest.raises(FileNotFoundError):
                load_api_key()


# ---------------------------------------------------------------------------
# HttpPagerDutyClient
# ---------------------------------------------------------------------------


class TestHttpPagerDutyClient:
    def test_sends_correct_headers_and_params(self) -> None:
        client = HttpPagerDutyClient("my-api-key")
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"incidents": [], "more": False}
        mock_resp.raise_for_status.return_value = None

        with patch.object(client._session, "get", return_value=mock_resp) as mock_get:
            result = client.get_incidents("2026-03-19T00:00:00Z", "2026-04-18T23:59:59Z", 0, 100)

        mock_get.assert_called_once()
        call_kwargs = mock_get.call_args
        assert "Authorization" in client._session.headers
        assert client._session.headers["Authorization"] == "Token token=my-api-key"
        params = call_kwargs.kwargs.get("params")
        assert params["statuses[]"] == "resolved"
        assert result == {"incidents": [], "more": False}

    def test_raises_on_http_error(self) -> None:
        client = HttpPagerDutyClient("bad-key")
        mock_resp = MagicMock()
        mock_resp.raise_for_status.side_effect = requests.HTTPError("401 Unauthorized")

        with patch.object(client._session, "get", return_value=mock_resp):
            with pytest.raises(Exception):
                client.get_incidents("2026-03-19T00:00:00Z", "2026-04-18T23:59:59Z", 0, 100)


# ---------------------------------------------------------------------------
# run() integration-style tests
# ---------------------------------------------------------------------------


class TestRun:
    def test_run_prints_mttr(self, tmp_path: Any, capsys: Any) -> None:
        key_dir = tmp_path / "pagerduty"
        key_dir.mkdir(parents=True)
        (key_dir / "PAGERDUTY_API_KEY").write_text("dummy-key")

        incidents = [
            make_incident("I1", "2026-04-01T10:00:00Z", "2026-04-01T11:00:00Z"),
        ]

        with patch.dict(os.environ, {"NEKOKAN_CONF_DIR": str(tmp_path)}):
            with patch("skills.mttr.mttr.HttpPagerDutyClient") as mock_client_cls:
                instance = mock_client_cls.return_value
                instance.get_incidents.return_value = {"incidents": incidents, "more": False}
                run()

        captured = capsys.readouterr()
        assert "MTTR" in captured.out
        assert "Resolved" in captured.out

    def test_run_with_keyword_filter(self, tmp_path: Any, capsys: Any) -> None:
        key_dir = tmp_path / "pagerduty"
        key_dir.mkdir(parents=True)
        (key_dir / "PAGERDUTY_API_KEY").write_text("dummy-key")

        incidents = [
            {
                "id": "I1", "status": "resolved", "title": "nekoxsrvx1 cronjob failed",
                "service": {"summary": "cronjob-service"},
                "created_at": "2026-04-01T10:00:00Z",
                "last_status_change_at": "2026-04-01T11:00:00Z",
            },
            {
                "id": "I2", "status": "resolved", "title": "disk full on web01",
                "service": {"summary": "web-service"},
                "created_at": "2026-04-01T12:00:00Z",
                "last_status_change_at": "2026-04-01T13:00:00Z",
            },
        ]

        with patch.dict(os.environ, {"NEKOKAN_CONF_DIR": str(tmp_path)}):
            with patch("skills.mttr.mttr.HttpPagerDutyClient") as mock_client_cls:
                instance = mock_client_cls.return_value
                instance.get_incidents.return_value = {"incidents": incidents, "more": False}
                run(keyword="nekoxsrvx1")

        captured = capsys.readouterr()
        assert "nekoxsrvx1" in captured.out
        assert "1" in captured.out

    def test_run_prints_no_incidents_message(self, tmp_path: Any, capsys: Any) -> None:
        key_dir = tmp_path / "pagerduty"
        key_dir.mkdir(parents=True)
        (key_dir / "PAGERDUTY_API_KEY").write_text("dummy-key")

        with patch.dict(os.environ, {"NEKOKAN_CONF_DIR": str(tmp_path)}):
            with patch("skills.mttr.mttr.HttpPagerDutyClient") as mock_client_cls:
                instance = mock_client_cls.return_value
                instance.get_incidents.return_value = {"incidents": [], "more": False}
                run()

        captured = capsys.readouterr()
        assert "resolved" in captured.out or "インシデント" in captured.out
