"""Configuration loader for the Ticket Triage Agent."""

import os
from pathlib import Path

import yaml


def load_config(config_path: str | None = None) -> dict:
    """Load configuration from YAML file with environment variable overrides."""
    if config_path is None:
        config_path = os.environ.get(
            "TRIAGE_CONFIG_PATH",
            str(Path(__file__).parent.parent / "config.yaml"),
        )

    with open(config_path) as f:
        config = yaml.safe_load(f)

    # Allow environment variable overrides for secrets
    env_overrides = {
        "JIRA_BASE_URL": ("board", "jira", "base_url"),
        "JIRA_EMAIL": ("board", "jira", "email"),
        "JIRA_API_TOKEN": ("board", "jira", "api_token"),
        "JIRA_PROJECT_KEY": ("board", "jira", "project_key"),
        "SLACK_SUPPORT_WEBHOOK": ("slack", "support_channel_webhook"),
        "SLACK_PRODUCT_WEBHOOK": ("slack", "product_channel_webhook"),
        "ANTHROPIC_API_KEY": ("anthropic", "api_key"),
    }

    for env_var, key_path in env_overrides.items():
        value = os.environ.get(env_var)
        if value:
            node = config
            for key in key_path[:-1]:
                node = node.setdefault(key, {})
            node[key_path[-1]] = value

    return config
