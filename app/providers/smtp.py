import re
import smtplib
from email.message import EmailMessage
from email.utils import formataddr
from html import unescape
from app.providers.base import Provider


class SMTPProvider(Provider):
    key = "smtp"
    title = "SMTP Email"
    config_fields = [
        {"name": "host", "type": "string", "required": True},
        {"name": "port", "type": "integer", "required": True},
        {"name": "from_email", "type": "email", "required": True},
        {"name": "use_tls", "type": "boolean", "required": False},
        {"name": "use_ssl", "type": "boolean", "required": False},
        {"name": "username", "type": "string", "required": False},
        {"name": "from_name", "type": "string", "required": False},
    ]
    secret_fields = ["password"]
    required_secret_fields = []

    def validate(self, config: dict, secrets: dict) -> None:
        # SMTP AUTH is optional; when a username is supplied, a password is required.
        for field in self.config_fields:
            if field.get("required") and not config.get(field["name"]):
                raise ValueError(f"Missing configuration field: {field['name']}")
        if config.get("username") and not secrets.get("password"):
            raise ValueError("Missing secret field: password")
        if not 1 <= int(config["port"]) <= 65535:
            raise ValueError("SMTP port must be between 1 and 65535")
        if config.get("use_tls") and config.get("use_ssl"):
            raise ValueError("Choose STARTTLS or SSL, not both")

    def _connect(self, config, secrets):
        host, port = config["host"], int(config["port"])
        server = smtplib.SMTP_SSL(host, port, timeout=20) if config.get("use_ssl") else smtplib.SMTP(host, port, timeout=20)
        server.ehlo()
        if config.get("use_tls"):
            server.starttls()
            server.ehlo()
        if config.get("username"):
            server.login(config["username"], secrets["password"])
        return server

    @staticmethod
    def _plain_from_html(html: str) -> str:
        html = re.sub(r"(?is)<(script|style).*?>.*?</\\1>", "", html)
        html = re.sub(r"(?i)<br\\s*/?>", "\n", html)
        html = re.sub(r"<[^>]+>", " ", html)
        return unescape(html).strip()

    def test_connection(self, config: dict, secrets: dict) -> dict:
        self.validate(config, secrets)
        server = self._connect(config, secrets)
        try:
            return {"success": True, "message": "SMTP connection and authentication succeeded"}
        finally:
            try: server.quit()
            except Exception: server.close()

    def send(self, config, secrets, recipient, subject, body, content_type="text"):
        self.validate(config, secrets)
        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = formataddr((config.get("from_name", ""), config["from_email"]))
        message["To"] = recipient
        if content_type == "html":
            message.set_content(self._plain_from_html(body) or "Please view this email in an HTML-compatible client.")
            message.add_alternative(body, subtype="html")
        elif content_type == "text":
            message.set_content(body)
        else:
            raise ValueError("content_type must be text or html")
        server = self._connect(config, secrets)
        try:
            refused = server.send_message(message)
            if refused:
                raise RuntimeError("SMTP server refused one or more recipients")
            return {"success": True, "message": "Message accepted by SMTP server"}
        finally:
            try: server.quit()
            except Exception: server.close()
