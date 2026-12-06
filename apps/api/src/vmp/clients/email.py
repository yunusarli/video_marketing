"""Email through SendGrid. The only module that talks to it."""

from typing import Any

import httpx

BASE_URL = "https://api.sendgrid.com"


class EmailError(Exception):
    pass


class EmailClient:
    def __init__(
        self,
        api_key: str,
        from_email: str,
        from_name: str = "",
        *,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 20.0,
    ) -> None:
        self.api_key = api_key
        self.from_email = from_email
        self.from_name = from_name
        self._http = httpx.Client(base_url=BASE_URL, transport=transport, timeout=timeout)

    @property
    def configured(self) -> bool:
        return bool(self.api_key and self.from_email)

    def send(self, to: str, subject: str, text: str, html: str) -> None:
        sender: dict[str, Any] = {"email": self.from_email}
        if self.from_name:
            sender["name"] = self.from_name
        payload = {
            "personalizations": [{"to": [{"email": to}]}],
            "from": sender,
            "subject": subject,
            "content": [
                {"type": "text/plain", "value": text},
                {"type": "text/html", "value": html},
            ],
        }
        try:
            response = self._http.post(
                "/v3/mail/send", json=payload, headers={"Authorization": f"Bearer {self.api_key}"}
            )
        except httpx.HTTPError as exc:
            raise EmailError(f"SendGrid could not be reached: {exc}") from exc
        if response.status_code >= 400:
            try:
                errors = response.json().get("errors") or []
                reason = "; ".join(str(e.get("message", "")) for e in errors)
            except (ValueError, AttributeError):
                reason = ""
            raise EmailError(
                f"SendGrid answered {response.status_code}: {reason or response.text[:300]}"
            )
