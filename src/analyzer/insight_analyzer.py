"""Analyzes insight / product-gap tickets for product team triage."""

from dataclasses import dataclass

import anthropic

from src.board.base import Ticket


@dataclass
class InsightClassification:
    """AI-generated classification of an insight ticket."""

    ticket: Ticket
    theme: str  # e.g., "Payments", "Onboarding", "Reporting"
    impact: str  # "low", "medium", "high"
    effort_estimate: str  # "small", "medium", "large"
    recommendation: str  # brief recommendation
    reasoning: str  # why this classification


class InsightAnalyzer:
    """Uses Claude to triage and classify insight/product-gap tickets."""

    def __init__(self, config: dict):
        anthropic_cfg = config.get("anthropic", {})
        self.claude = anthropic.Anthropic(api_key=anthropic_cfg.get("api_key"))
        self.model = anthropic_cfg.get("model", "claude-sonnet-4-20250514")

    def classify_tickets(self, tickets: list[Ticket]) -> list[InsightClassification]:
        """Classify each insight ticket using Claude."""
        if not tickets:
            return []

        # Batch tickets for efficiency (analyze up to 30 at a time)
        classifications: list[InsightClassification] = []
        for batch_start in range(0, len(tickets), 30):
            batch = tickets[batch_start:batch_start + 30]
            batch_results = self._classify_batch(batch)
            classifications.extend(batch_results)

        return classifications

    def _classify_batch(self, tickets: list[Ticket]) -> list[InsightClassification]:
        """Send a batch of tickets to Claude for classification."""
        ticket_blocks = []
        for t in tickets:
            desc_preview = (t.description or "No description")[:500]
            ticket_blocks.append(
                f"TICKET {t.key}:\n"
                f"  Summary: {t.summary}\n"
                f"  Type: {t.issue_type}\n"
                f"  Labels: {', '.join(t.labels) if t.labels else 'none'}\n"
                f"  Components: {', '.join(t.components) if t.components else 'none'}\n"
                f"  Reporter: {t.reporter or 'unknown'}\n"
                f"  Description: {desc_preview}\n"
            )

        prompt = f"""You are an assistant helping a product manager at a SaaS fintech company
triage insight and product-gap tickets raised by the support team.

For each ticket below, provide a classification in this exact format (one block per ticket):

TICKET: <key>
THEME: <product area, e.g., Payments, Onboarding, Reporting, Compliance, User Management>
IMPACT: <low | medium | high>
EFFORT: <small | medium | large>
RECOMMENDATION: <one sentence: investigate, deprioritize, add-to-roadmap, needs-more-info, or quick-win>
REASONING: <one sentence explaining your classification>

Guidelines:
- IMPACT = how many users/how much revenue this affects. High = broad impact or revenue-critical.
- EFFORT = rough engineering effort. Small = days, medium = sprint, large = multi-sprint.
- If the description is too vague to classify properly, set recommendation to "needs-more-info".
- For fintech, compliance and payment issues should generally be rated higher impact.

TICKETS:
{chr(10).join(ticket_blocks)}"""

        response = self.claude.messages.create(
            model=self.model,
            max_tokens=2000,
            messages=[{"role": "user", "content": prompt}],
        )

        return self._parse_classifications(response.content[0].text, tickets)

    def _parse_classifications(
        self, response_text: str, tickets: list[Ticket]
    ) -> list[InsightClassification]:
        """Parse Claude's structured response into InsightClassification objects."""
        ticket_map = {t.key: t for t in tickets}
        classifications: list[InsightClassification] = []

        current_key = None
        current_data: dict[str, str] = {}

        for line in response_text.strip().split("\n"):
            line = line.strip()
            if not line:
                continue

            if line.startswith("TICKET:"):
                # Save previous ticket if exists
                if current_key and current_key in ticket_map:
                    classifications.append(self._build_classification(
                        ticket_map[current_key], current_data
                    ))
                current_key = line.split(":", 1)[1].strip()
                current_data = {}
            elif ":" in line:
                field_name, value = line.split(":", 1)
                current_data[field_name.strip().lower()] = value.strip()

        # Don't forget the last ticket
        if current_key and current_key in ticket_map:
            classifications.append(self._build_classification(
                ticket_map[current_key], current_data
            ))

        return classifications

    @staticmethod
    def _build_classification(ticket: Ticket, data: dict) -> InsightClassification:
        return InsightClassification(
            ticket=ticket,
            theme=data.get("theme", "Uncategorized"),
            impact=data.get("impact", "medium"),
            effort_estimate=data.get("effort", "medium"),
            recommendation=data.get("recommendation", "investigate"),
            reasoning=data.get("reasoning", ""),
        )

    def generate_insight_summary(
        self, classifications: list[InsightClassification]
    ) -> str:
        """Generate a high-level summary of all insight tickets for the product team."""
        if not classifications:
            return "No new insight or product-gap tickets to review this period."

        # Build structured data for Claude
        by_theme: dict[str, list[InsightClassification]] = {}
        by_impact: dict[str, int] = {"high": 0, "medium": 0, "low": 0}
        by_recommendation: dict[str, int] = {}

        for c in classifications:
            by_theme.setdefault(c.theme, []).append(c)
            by_impact[c.impact] = by_impact.get(c.impact, 0) + 1
            by_recommendation[c.recommendation] = by_recommendation.get(c.recommendation, 0) + 1

        detail_lines = []
        for c in classifications:
            detail_lines.append(
                f"- [{c.ticket.key}] {c.ticket.summary} | Theme: {c.theme} | "
                f"Impact: {c.impact} | Effort: {c.effort_estimate} | "
                f"Rec: {c.recommendation}"
            )

        prompt = f"""You are an assistant helping a product manager at a SaaS fintech company.
Write a concise triage summary for the product team. This will be posted in a Slack channel
visible only to the product team.

Structure your summary as:
1. Overview: Total count, distribution by impact level.
2. Themes: Group tickets by product area. For each theme, note count and highlight the
   most important tickets.
3. Quick wins: List any tickets classified as quick-wins.
4. Roadmap candidates: List tickets recommended for the roadmap with brief reasoning.
5. Needs attention: Tickets that need more info before they can be triaged.
6. Recommendations: 2-3 suggested next steps for the PM.

DATA:
- Total insight tickets: {len(classifications)}
- By impact: {by_impact}
- By recommendation: {by_recommendation}
- Themes found: {list(by_theme.keys())}

TICKET DETAILS:
{chr(10).join(detail_lines)}

Write in a professional but direct tone. Use bullet points. Keep it scannable.
Do NOT use markdown headers — this will be posted in Slack."""

        response = self.claude.messages.create(
            model=self.model,
            max_tokens=2000,
            messages=[{"role": "user", "content": prompt}],
        )
        return response.content[0].text
