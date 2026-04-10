"""Ticket Triage Agent — CLI entry point.

Two workflows:
  1. support-report  — Metrics + escalation quality → support Slack channel
  2. insight-report  — Product-gap triage summary → product Slack channel
"""

import argparse
import json
import logging
import sys
from datetime import datetime, timedelta, timezone

from src.config import load_config
from src.board.jira_client import JiraClient
from src.analyzer.support_analyzer import SupportAnalyzer
from src.analyzer.insight_analyzer import InsightAnalyzer
from src.reporter.support_report import build_support_report
from src.reporter.insight_report import build_insight_report
from src.slack.notifier import SlackNotifier

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("triage-agent")


def build_board_client(config: dict) -> JiraClient:
    """Instantiate the board client based on config."""
    provider = config.get("board", {}).get("provider", "jira")
    if provider != "jira":
        raise ValueError(f"Unsupported board provider: {provider}")

    jira_cfg = config["board"]["jira"]
    return JiraClient(
        base_url=jira_cfg["base_url"],
        email=jira_cfg["email"],
        api_token=jira_cfg["api_token"],
        project_key=jira_cfg["project_key"],
    )


def resolve_period(args, config: dict) -> tuple[datetime, datetime]:
    """Determine the reporting period from CLI args or config defaults."""
    now = datetime.now(timezone.utc)
    days = args.days or config.get("report", {}).get("default_period_days", 7)
    period_start = now - timedelta(days=days)
    return period_start, now


def run_support_report(args, config: dict):
    """Execute the support report workflow."""
    logger.info("Starting support report workflow")

    board = build_board_client(config)
    period_start, period_end = resolve_period(args, config)

    # Fetch support tickets
    support_cfg = config.get("support_filters", {})
    tickets = board.fetch_tickets(
        since=period_start,
        until=period_end,
        issue_types=support_cfg.get("issue_types"),
        labels=support_cfg.get("labels") or None,
    )
    logger.info("Fetched %d support tickets", len(tickets))

    # Analyze
    analyzer = SupportAnalyzer(config)
    metrics = analyzer.compute_metrics(tickets)
    logger.info(
        "Metrics: total=%d, open=%d, resolved=%d, quality_flags=%d",
        metrics.total_tickets, metrics.open_count,
        metrics.resolved_count, metrics.needs_review_count,
    )

    # AI summary
    ai_summary = analyzer.generate_ai_summary(tickets, metrics)
    logger.info("AI summary generated")

    # Build report
    board_url = config.get("board", {}).get("jira", {}).get("base_url")
    payload = build_support_report(metrics, ai_summary, period_start, period_end, board_url)

    # Post or print
    if args.dry_run:
        print(json.dumps(payload, indent=2))
        logger.info("Dry run — report printed to stdout")
    else:
        notifier = SlackNotifier(config)
        success = notifier.post_support_report(payload)
        if success:
            logger.info("Support report posted to Slack")
        else:
            logger.error("Failed to post support report")
            sys.exit(1)


def run_insight_report(args, config: dict):
    """Execute the insight/product-gap triage workflow."""
    logger.info("Starting insight report workflow")

    board = build_board_client(config)
    period_start, period_end = resolve_period(args, config)

    # Fetch insight tickets
    insight_cfg = config.get("insight_filters", {})
    tickets = board.fetch_tickets(
        since=period_start,
        until=period_end,
        issue_types=insight_cfg.get("issue_types"),
        labels=insight_cfg.get("labels") or None,
    )
    logger.info("Fetched %d insight tickets", len(tickets))

    # Classify with AI
    analyzer = InsightAnalyzer(config)
    classifications = analyzer.classify_tickets(tickets)
    logger.info("Classified %d tickets", len(classifications))

    # Generate summary
    ai_summary = analyzer.generate_insight_summary(classifications)
    logger.info("Insight summary generated")

    # Build report
    board_url = config.get("board", {}).get("jira", {}).get("base_url")
    payload = build_insight_report(classifications, ai_summary, period_start, period_end, board_url)

    # Post or print
    if args.dry_run:
        print(json.dumps(payload, indent=2))
        logger.info("Dry run — report printed to stdout")
    else:
        notifier = SlackNotifier(config)
        success = notifier.post_insight_report(payload)
        if success:
            logger.info("Insight report posted to Slack")
        else:
            logger.error("Failed to post insight report")
            sys.exit(1)


def main():
    parser = argparse.ArgumentParser(
        description="Ticket Triage Agent — automated support and product insight reporting",
    )
    parser.add_argument(
        "--config", "-c",
        default=None,
        help="Path to config.yaml (default: config.yaml in project root)",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # Support report subcommand
    sp_support = subparsers.add_parser(
        "support-report",
        help="Generate support activity report and post to support Slack channel",
    )
    sp_support.add_argument(
        "--days", "-d", type=int, default=None,
        help="Lookback period in days (default: from config, usually 7)",
    )
    sp_support.add_argument(
        "--dry-run", action="store_true",
        help="Print the Slack payload to stdout instead of posting",
    )

    # Insight report subcommand
    sp_insight = subparsers.add_parser(
        "insight-report",
        help="Generate product insight triage report and post to product Slack channel",
    )
    sp_insight.add_argument(
        "--days", "-d", type=int, default=None,
        help="Lookback period in days (default: from config, usually 7)",
    )
    sp_insight.add_argument(
        "--dry-run", action="store_true",
        help="Print the Slack payload to stdout instead of posting",
    )

    args = parser.parse_args()
    config = load_config(args.config)

    if args.command == "support-report":
        run_support_report(args, config)
    elif args.command == "insight-report":
        run_insight_report(args, config)


if __name__ == "__main__":
    main()
