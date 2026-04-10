"""Posts formatted reports to Slack via incoming webhooks."""

import json
import logging

import requests

logger = logging.getLogger(__name__)


class SlackNotifier:
    """Sends Slack Block Kit messages via webhook URLs."""

    def __init__(self, config: dict):
        slack_cfg = config.get("slack", {})
        self.support_webhook = slack_cfg.get("support_channel_webhook")
        self.product_webhook = slack_cfg.get("product_channel_webhook")

    def post_support_report(self, payload: dict) -> bool:
        """Post the support report to the support Slack channel."""
        if not self.support_webhook:
            logger.error("Support channel webhook not configured")
            return False
        return self._post(self.support_webhook, payload)

    def post_insight_report(self, payload: dict) -> bool:
        """Post the insight report to the product Slack channel."""
        if not self.product_webhook:
            logger.error("Product channel webhook not configured")
            return False
        return self._post(self.product_webhook, payload)

    @staticmethod
    def _post(webhook_url: str, payload: dict) -> bool:
        """Send a payload to a Slack webhook."""
        try:
            resp = requests.post(
                webhook_url,
                data=json.dumps(payload),
                headers={"Content-Type": "application/json"},
                timeout=30,
            )
            if resp.status_code != 200 or resp.text != "ok":
                logger.error(
                    "Slack webhook returned %s: %s", resp.status_code, resp.text
                )
                return False
            logger.info("Successfully posted to Slack")
            return True
        except requests.RequestException as e:
            logger.error("Failed to post to Slack: %s", e)
            return False
