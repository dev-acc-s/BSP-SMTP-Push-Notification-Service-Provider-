from abc import ABC, abstractmethod


class Provider(ABC):
    key: str
    title: str
    config_fields: list[dict] = []
    secret_fields: list[str] = []
    required_secret_fields: list[str] = []

    def validate(self, config: dict, secrets: dict) -> None:
        for field in self.config_fields:
            if field.get("required") and not config.get(field["name"]):
                raise ValueError(f"Missing configuration field: {field['name']}")
        for name in self.required_secret_fields:
            if not secrets.get(name):
                raise ValueError(f"Missing secret field: {name}")

    @abstractmethod
    def test_connection(self, config: dict, secrets: dict) -> dict: ...

    @abstractmethod
    def send(self, config: dict, secrets: dict, recipient: str, subject: str, body: str, content_type: str = "text") -> dict: ...
