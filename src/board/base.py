"""Abstract base class for board integrations."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Ticket:
    """Normalized ticket representation across any board provider."""

    id: str
    key: str
    summary: str
    description: str | None
    issue_type: str
    status: str
    priority: str | None
    labels: list[str] = field(default_factory=list)
    assignee: str | None = None
    reporter: str | None = None
    created: datetime | None = None
    updated: datetime | None = None
    resolution: str | None = None
    components: list[str] = field(default_factory=list)
    custom_fields: dict = field(default_factory=dict)

    @property
    def description_length(self) -> int:
        return len(self.description) if self.description else 0

    @property
    def has_description(self) -> bool:
        return bool(self.description and self.description.strip())


class BoardClient(ABC):
    """Abstract interface for a project board."""

    @abstractmethod
    def fetch_tickets(
        self,
        since: datetime,
        until: datetime | None = None,
        issue_types: list[str] | None = None,
        labels: list[str] | None = None,
    ) -> list[Ticket]:
        """Fetch tickets created within the given time window."""

    @abstractmethod
    def fetch_ticket(self, ticket_key: str) -> Ticket:
        """Fetch a single ticket by key."""
