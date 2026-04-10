"""Analyzes support tickets for quality, metrics, and escalation hygiene."""

from dataclasses import dataclass, field

import anthropic

from src.board.base import Ticket


@dataclass
class QualityFlag:
    """A ticket flagged for poor escalation quality."""

    ticket: Ticket
    reasons: list[str]
    severity: str  # "low", "medium", "high"


@dataclass
class SupportMetrics:
    """High-level metrics for a support reporting period."""

    total_tickets: int = 0
    by_type: dict[str, int] = field(default_factory=dict)
    by_priority: dict[str, int] = field(default_factory=dict)
    by_status: dict[str, int] = field(default_factory=dict)
    by_assignee: dict[str, int] = field(default_factory=dict)
    by_component: dict[str, int] = field(default_factory=dict)
    resolved_count: int = 0
    open_count: int = 0
    avg_description_length: float = 0.0
    quality_flags: list[QualityFlag] = field(default_factory=list)

    @property
    def needs_review_count(self) -> int:
        return len(self.quality_flags)


class SupportAnalyzer:
    """Computes metrics and runs quality checks on support tickets."""

    RESOLVED_STATUSES = {"Done", "Closed", "Resolved", "Won't Do", "Won't Fix"}

    def __init__(self, config: dict):
        self.quality_config = config.get("quality", {})
        self.min_desc_length = self.quality_config.get("min_description_length", 100)
        self.required_fields = self.quality_config.get("required_fields", ["description", "priority"])
        self.expected_sections = self.quality_config.get("expected_sections", [])

        anthropic_cfg = config.get("anthropic", {})
        self.claude = anthropic.Anthropic(api_key=anthropic_cfg.get("api_key"))
        self.model = anthropic_cfg.get("model", "claude-sonnet-4-20250514")

    def compute_metrics(self, tickets: list[Ticket]) -> SupportMetrics:
        """Compute aggregate metrics from a list of tickets."""
        metrics = SupportMetrics(total_tickets=len(tickets))

        total_desc_len = 0
        for ticket in tickets:
            # By type
            metrics.by_type[ticket.issue_type] = metrics.by_type.get(ticket.issue_type, 0) + 1

            # By priority
            prio = ticket.priority or "None"
            metrics.by_priority[prio] = metrics.by_priority.get(prio, 0) + 1

            # By status
            metrics.by_status[ticket.status] = metrics.by_status.get(ticket.status, 0) + 1

            # By assignee
            assignee = ticket.assignee or "Unassigned"
            metrics.by_assignee[assignee] = metrics.by_assignee.get(assignee, 0) + 1

            # By component
            for comp in ticket.components:
                metrics.by_component[comp] = metrics.by_component.get(comp, 0) + 1

            # Resolution
            if ticket.status in self.RESOLVED_STATUSES:
                metrics.resolved_count += 1
            else:
                metrics.open_count += 1

            # Description length
            total_desc_len += ticket.description_length

            # Quality check
            flag = self._check_quality(ticket)
            if flag:
                metrics.quality_flags.append(flag)

        if tickets:
            metrics.avg_description_length = total_desc_len / len(tickets)

        return metrics

    def _check_quality(self, ticket: Ticket) -> QualityFlag | None:
        """Check a single ticket for escalation quality issues."""
        reasons: list[str] = []

        # Check description presence and length
        if not ticket.has_description:
            reasons.append("Missing description entirely")
        elif ticket.description_length < self.min_desc_length:
            reasons.append(
                f"Description too short ({ticket.description_length} chars, "
                f"minimum {self.min_desc_length})"
            )

        # Check required fields
        if "priority" in self.required_fields and not ticket.priority:
            reasons.append("Missing priority")

        # Check for expected sections in the description
        if ticket.has_description and self.expected_sections:
            desc_lower = ticket.description.lower()
            missing = [s for s in self.expected_sections if s.lower() not in desc_lower]
            if missing:
                reasons.append(f"Missing sections: {', '.join(missing)}")

        if not reasons:
            return None

        severity = "high" if len(reasons) >= 3 or not ticket.has_description else (
            "medium" if len(reasons) >= 2 else "low"
        )
        return QualityFlag(ticket=ticket, reasons=reasons, severity=severity)

    def generate_ai_summary(self, tickets: list[Ticket], metrics: SupportMetrics) -> str:
        """Use Claude to generate a natural-language summary of support activity."""
        ticket_summaries = []
        for t in tickets[:50]:  # Cap to avoid exceeding context
            ticket_summaries.append(
                f"- [{t.key}] ({t.issue_type} | {t.priority or 'No priority'} | {t.status}) "
                f"{t.summary}"
            )

        quality_notes = []
        for flag in metrics.quality_flags:
            quality_notes.append(
                f"- [{flag.ticket.key}] {flag.ticket.summary} — Issues: {'; '.join(flag.reasons)}"
            )

        prompt = f"""You are an assistant helping a product manager at a SaaS fintech company
review their support ticket activity. Analyze the following support data and write a concise
executive summary (3-5 paragraphs) covering:

1. Overall activity: volume, trends, and distribution across types/priorities.
2. Resolution status: how many are resolved vs open.
3. Escalation quality: highlight the {metrics.needs_review_count} tickets that need quality
   improvement. Call out patterns (e.g., are certain reporters consistently writing poor tickets?
   Are certain issue types more likely to have poor descriptions?).
4. Actionable recommendations for the support team.

METRICS:
- Total tickets: {metrics.total_tickets}
- By type: {metrics.by_type}
- By priority: {metrics.by_priority}
- By status: {metrics.by_status}
- Resolved: {metrics.resolved_count}, Open: {metrics.open_count}
- Avg description length: {metrics.avg_description_length:.0f} chars
- Tickets needing quality review: {metrics.needs_review_count}

TICKETS:
{chr(10).join(ticket_summaries)}

QUALITY FLAGS:
{chr(10).join(quality_notes) if quality_notes else "None — all tickets meet quality standards."}

Write in a professional but direct tone. Use bullet points where helpful.
Do NOT use markdown headers — this will be posted in Slack."""

        response = self.claude.messages.create(
            model=self.model,
            max_tokens=1500,
            messages=[{"role": "user", "content": prompt}],
        )
        return response.content[0].text
