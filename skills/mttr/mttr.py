from __future__ import annotations

import argparse
import os
from abc import ABC, abstractmethod
from datetime import UTC, datetime, timedelta
from typing import Any

import requests


class PagerDutyClient(ABC):
    @abstractmethod
    def get_incidents(
        self,
        since: str,
        until: str,
        offset: int,
        limit: int,
    ) -> dict[str, Any]:
        pass


class HttpPagerDutyClient(PagerDutyClient):
    _BASE_URL = "https://api.pagerduty.com"

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key
        self._session = requests.Session()
        self._session.headers.update(
            {
                "Authorization": f"Token token={api_key}",
                "Accept": "application/vnd.pagerduty+json;version=2",
            }
        )

    def get_incidents(
        self,
        since: str,
        until: str,
        offset: int,
        limit: int,
    ) -> dict[str, Any]:
        resp = self._session.get(
            f"{self._BASE_URL}/incidents",
            params={
                "since": since,
                "until": until,
                "statuses[]": "resolved",
                "limit": limit,
                "offset": offset,
            },
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json()


def load_api_key() -> str:
    conf_dir = os.environ.get("NEKOKAN_CONF_DIR")
    if not conf_dir:
        raise RuntimeError("環境変数 NEKOKAN_CONF_DIR が設定されていません")
    key_path = os.path.join(conf_dir, "pagerduty", "PAGERDUTY_API_KEY")
    with open(key_path) as f:
        return f.read().strip()


def fetch_resolved_incidents(
    client: PagerDutyClient,
    since: datetime,
    until: datetime,
) -> list[dict[str, Any]]:
    since_str = since.strftime("%Y-%m-%dT%H:%M:%SZ")
    until_str = until.strftime("%Y-%m-%dT%H:%M:%SZ")

    incidents: list[dict[str, Any]] = []
    limit = 100
    offset = 0

    while True:
        data = client.get_incidents(since_str, until_str, offset, limit)
        batch: list[dict[str, Any]] = data.get("incidents", [])
        resolved = [i for i in batch if i.get("status") == "resolved"]
        incidents.extend(resolved)

        if not data.get("more", False):
            break
        offset += limit

    return incidents


def filter_incidents(incidents: list[dict[str, Any]], keyword: str) -> list[dict[str, Any]]:
    kw = keyword.lower()
    return [
        i for i in incidents
        if kw in i.get("title", "").lower()
        or kw in (i.get("service") or {}).get("summary", "").lower()
    ]


def calculate_mttr(incidents: list[dict[str, Any]]) -> float | None:
    if not incidents:
        return None

    durations: list[float] = []
    for incident in incidents:
        created_at = incident.get("created_at")
        resolved_at = incident.get("last_status_change_at")
        if not created_at or not resolved_at:
            continue
        created = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
        resolved = datetime.fromisoformat(resolved_at.replace("Z", "+00:00"))
        duration = (resolved - created).total_seconds()
        if duration >= 0:
            durations.append(duration)

    if not durations:
        return None
    return sum(durations) / len(durations)


def format_duration(seconds: float) -> str:
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    if hours > 0:
        return f"{hours}h {minutes}m {secs}s"
    if minutes > 0:
        return f"{minutes}m {secs}s"
    return f"{secs}s"


def run(keyword: str | None = None) -> None:
    api_key = load_api_key()
    client = HttpPagerDutyClient(api_key)

    until = datetime.now(UTC)
    since = until - timedelta(days=30)

    print("PagerDuty MTTR を計算中...")
    print(f"期間: {since.strftime('%Y-%m-%d')} 〜 {until.strftime('%Y-%m-%d')}")
    if keyword:
        print(f"フィルター: '{keyword}'")

    incidents = fetch_resolved_incidents(client, since, until)

    if keyword:
        incidents = filter_incidents(incidents, keyword)

    if not incidents:
        print("対象期間内に resolved なインシデントがありませんでした。")
        return

    mttr_seconds = calculate_mttr(incidents)

    if mttr_seconds is None:
        print("MTTR を計算できるインシデントがありませんでした。")
        return

    print(f"Resolved インシデント数: {len(incidents)}")
    print(f"MTTR: {format_duration(mttr_seconds)} ({mttr_seconds:.1f} 秒)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="PagerDuty MTTR 計算")
    parser.add_argument("keyword", nargs="?", default=None, help="filter by service name or title")
    args = parser.parse_args()
    run(keyword=args.keyword)
