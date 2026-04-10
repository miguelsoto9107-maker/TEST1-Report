"""Jira board integration."""

from datetime import datetime

import requests

from .base import BoardClient, Ticket


class JiraClient(BoardClient):
    """Fetches tickets from Jira Cloud via REST API v3."""

    def __init__(self, base_url: str, email: str, api_token: str, project_key: str):
        self.base_url = base_url.rstrip("/")
        self.project_key = project_key
        self.session = requests.Session()
        self.session.auth = (email, api_token)
        self.session.headers.update({"Accept": "application/json"})

    def _search(self, jql: str, max_results: int = 200) -> list[dict]:
        """Run a JQL search and return all matching issues."""
        url = f"{self.base_url}/rest/api/3/search"
        all_issues: list[dict] = []
        start_at = 0

        while True:
            resp = self.session.get(
                url,
                params={
                    "jql": jql,
                    "startAt": start_at,
                    "maxResults": min(max_results - len(all_issues), 100),
                    "fields": ",".join([
                        "summary", "description", "issuetype", "status",
                        "priority", "labels", "assignee", "reporter",
                        "created", "updated", "resolution", "components",
                    ]),
                },
            )
            resp.raise_for_status()
            data = resp.json()
            all_issues.extend(data["issues"])

            if len(all_issues) >= data["total"] or len(all_issues) >= max_results:
                break
            start_at = len(all_issues)

        return all_issues

    def _parse_ticket(self, issue: dict) -> Ticket:
        """Convert a Jira issue dict into a normalized Ticket."""
        fields = issue["fields"]

        # Jira API v3 returns description as Atlassian Document Format (ADF).
        # Extract plain text from it.
        description = self._extract_text_from_adf(fields.get("description"))

        assignee = fields.get("assignee")
        reporter = fields.get("reporter")
        resolution = fields.get("resolution")

        return Ticket(
            id=issue["id"],
            key=issue["key"],
            summary=fields.get("summary", ""),
            description=description,
            issue_type=fields.get("issuetype", {}).get("name", "Unknown"),
            status=fields.get("status", {}).get("name", "Unknown"),
            priority=fields.get("priority", {}).get("name") if fields.get("priority") else None,
            labels=fields.get("labels", []),
            assignee=assignee.get("displayName") if assignee else None,
            reporter=reporter.get("displayName") if reporter else None,
            created=self._parse_date(fields.get("created")),
            updated=self._parse_date(fields.get("updated")),
            resolution=resolution.get("name") if resolution else None,
            components=[c.get("name", "") for c in fields.get("components", [])],
        )

    def fetch_tickets(
        self,
        since: datetime,
        until: datetime | None = None,
        issue_types: list[str] | None = None,
        labels: list[str] | None = None,
    ) -> list[Ticket]:
        since_str = since.strftime("%Y-%m-%d")
        jql_parts = [
            f'project = "{self.project_key}"',
            f'created >= "{since_str}"',
        ]

        if until:
            until_str = until.strftime("%Y-%m-%d")
            jql_parts.append(f'created <= "{until_str}"')

        if issue_types:
            types_str = ", ".join(f'"{t}"' for t in issue_types)
            jql_parts.append(f"issuetype in ({types_str})")

        if labels:
            label_clauses = [f'labels = "{label}"' for label in labels]
            jql_parts.append(f"({' OR '.join(label_clauses)})")

        jql = " AND ".join(jql_parts) + " ORDER BY created DESC"
        issues = self._search(jql)
        return [self._parse_ticket(issue) for issue in issues]

    def fetch_ticket(self, ticket_key: str) -> Ticket:
        url = f"{self.base_url}/rest/api/3/issue/{ticket_key}"
        resp = self.session.get(
            url,
            params={
                "fields": ",".join([
                    "summary", "description", "issuetype", "status",
                    "priority", "labels", "assignee", "reporter",
                    "created", "updated", "resolution", "components",
                ]),
            },
        )
        resp.raise_for_status()
        return self._parse_ticket(resp.json())

    @staticmethod
    def _extract_text_from_adf(adf: dict | None) -> str | None:
        """Recursively extract plain text from Atlassian Document Format."""
        if adf is None:
            return None

        if isinstance(adf, str):
            return adf

        texts: list[str] = []

        def _walk(node: dict | list):
            if isinstance(node, list):
                for item in node:
                    _walk(item)
                return
            if isinstance(node, dict):
                if node.get("type") == "text":
                    texts.append(node.get("text", ""))
                for child in node.get("content", []):
                    _walk(child)

        _walk(adf)
        return "\n".join(texts) if texts else None

    @staticmethod
    def _parse_date(date_str: str | None) -> datetime | None:
        if not date_str:
            return None
        # Jira dates: "2024-01-15T10:30:00.000+0000"
        try:
            return datetime.fromisoformat(date_str.replace("+0000", "+00:00"))
        except (ValueError, AttributeError):
            return None
