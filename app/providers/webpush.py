import json
from app.providers.base import Provider


class WebPushProvider(Provider):
    key = "webpush"
    title = "Web Push"
    config_fields = [
        {"name": "vapid_public_key", "type": "string", "required": True},
        {"name": "vapid_subject", "type": "string", "required": True},
    ]
    secret_fields = ["vapid_private_key"]
    required_secret_fields = ["vapid_private_key"]

    def validate(self, config, secrets):
        super().validate(config, secrets)
        subject = config["vapid_subject"]
        if not (subject.startswith("mailto:") or subject.startswith("https://")):
            raise ValueError("vapid_subject must start with mailto: or https://")

    def test_connection(self, config, secrets):
        self.validate(config, secrets)
        return {"success": True, "message": "VAPID configuration is valid"}

    def send(self, config, secrets, recipient, subject, body, content_type="application/json"):
        self.validate(config, secrets)
        from pywebpush import webpush
        response = webpush(
            subscription_info=json.loads(recipient),
            data=body,
            vapid_private_key=secrets["vapid_private_key"],
            vapid_claims={"sub": config["vapid_subject"]},
        )
        return {"success": True, "message": "Push service accepted notification", "provider_status": getattr(response, "status_code", None)}
