# Ticket Triage Agent

Automated support ticket reporting and product insight triage for SaaS fintech teams. Pulls tickets from your Jira board, analyzes them with Claude, and posts formatted reports to Slack.

## What It Does

### Workflow 1: Support Activity Report → Support Slack Channel

- Fetches all support/escalation tickets created in a given period
- Computes metrics: total volume, breakdown by type/priority/status/assignee
- Runs **escalation quality checks** on every ticket:
  - Is the description present and detailed enough?
  - Are required fields (priority, etc.) filled in?
  - Does the description include expected sections (steps to reproduce, expected vs actual behavior)?
- Flags tickets that need quality review, with severity ratings
- Uses Claude to generate a natural-language executive summary
- Posts a rich Block Kit report to the **support** Slack channel

### Workflow 2: Insight / Product Gap Triage → Product Slack Channel

- Fetches tickets labeled as insights or product gaps by the support team
- Uses Claude to classify each ticket:
  - **Theme** (Payments, Onboarding, Compliance, etc.)
  - **Impact** (low / medium / high)
  - **Effort estimate** (small / medium / large)
  - **Recommendation** (add-to-roadmap, quick-win, investigate, needs-more-info, deprioritize)
- Generates a triage summary grouped by theme and priority
- Posts the report to a **product-only** Slack channel

## Setup

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure

Copy the example config and fill in your values:

```bash
cp config.example.yaml config.yaml
```

You need:
- **Jira API token** — [Create one here](https://id.atlassian.com/manage-profile/security/api-tokens)
- **Slack incoming webhooks** — Create two webhooks (one for support, one for product channel) in your Slack workspace
- **Anthropic API key** — [Get one here](https://console.anthropic.com/)

Alternatively, set environment variables (these override config.yaml):

```bash
export JIRA_BASE_URL=https://your-company.atlassian.net
export JIRA_EMAIL=you@company.com
export JIRA_API_TOKEN=your-token
export JIRA_PROJECT_KEY=SUP
export SLACK_SUPPORT_WEBHOOK=https://hooks.slack.com/services/...
export SLACK_PRODUCT_WEBHOOK=https://hooks.slack.com/services/...
export ANTHROPIC_API_KEY=sk-ant-...
```

### 3. Customize quality rules

In `config.yaml`, adjust the `quality` section to match your team's standards:

```yaml
quality:
  min_description_length: 100
  required_fields:
    - description
    - priority
  expected_sections:
    - steps to reproduce
    - expected behavior
    - actual behavior
```

### 4. Customize ticket filters

Define which issue types and labels map to "support" vs "insight" tickets:

```yaml
support_filters:
  issue_types: [Bug, Support, Escalation, Task]

insight_filters:
  labels: [insight, product-gap, feature-request]
  issue_types: [Insight, Product Gap]
```

## Usage

### Support Report

```bash
# Post the last 7 days of support activity to Slack
python -m src.main support-report

# Custom period (last 14 days)
python -m src.main support-report --days 14

# Dry run — print the Slack payload to stdout
python -m src.main support-report --dry-run
```

### Insight / Product Gap Report

```bash
# Post the last 7 days of insight tickets to Slack
python -m src.main insight-report

# Custom period
python -m src.main insight-report --days 30

# Dry run
python -m src.main insight-report --dry-run
```

### Run Both

```bash
python -m src.main support-report && python -m src.main insight-report
```

## Scheduling (Cron / CI)

Run on a weekly schedule. Example cron entry (every Monday at 9am):

```cron
0 9 * * 1 cd /path/to/project && python -m src.main support-report && python -m src.main insight-report
```

Or use a GitHub Action, Airflow DAG, or any scheduler of your choice.

## Project Structure

```
├── config.example.yaml          # Configuration template
├── requirements.txt             # Python dependencies
└── src/
    ├── main.py                  # CLI entry point (both workflows)
    ├── config.py                # Config loader (YAML + env vars)
    ├── board/
    │   ├── base.py              # Ticket model + abstract BoardClient
    │   └── jira_client.py       # Jira Cloud REST API integration
    ├── analyzer/
    │   ├── support_analyzer.py  # Metrics, quality checks, AI summary
    │   └── insight_analyzer.py  # AI classification + triage summary
    ├── reporter/
    │   ├── support_report.py    # Slack Block Kit builder (support)
    │   └── insight_report.py    # Slack Block Kit builder (product)
    └── slack/
        └── notifier.py          # Webhook-based Slack posting
```

## Extending

- **Add a new board provider** — implement `BoardClient` (see `src/board/base.py`) for Linear, Asana, etc.
- **Add more quality rules** — extend `SupportAnalyzer._check_quality()` in `src/analyzer/support_analyzer.py`
- **Change report formatting** — edit the Block Kit builders in `src/reporter/`
