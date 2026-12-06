"""Email notices: the SendGrid client, and which notices are mailed to the owner."""

import json

import httpx
import pytest

from tests.test_handlers import enqueue, run_jobs
from vmp import models as m
from vmp.clients.email import EmailClient, EmailError
from vmp.notifications import notify


@pytest.fixture(autouse=True)
def mail_on(request):
    if "services" in request.fixturenames:
        request.getfixturevalue("services").email.configured = True


def client_with(handler) -> EmailClient:
    return EmailClient(
        "sg-key", "developer@example.com", "Video Marketing", transport=httpx.MockTransport(handler)
    )


def test_the_client_sends_one_message_through_sendgrid():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(202)

    client_with(handler).send("owner@example.com", "A slot was skipped", "Plain", "<p>Html</p>")

    assert seen["url"] == "https://api.sendgrid.com/v3/mail/send"
    assert seen["auth"] == "Bearer sg-key"
    body = seen["body"]
    assert body["personalizations"] == [{"to": [{"email": "owner@example.com"}]}]
    assert body["from"] == {"email": "developer@example.com", "name": "Video Marketing"}
    assert body["subject"] == "A slot was skipped"
    assert body["content"] == [
        {"type": "text/plain", "value": "Plain"},
        {"type": "text/html", "value": "<p>Html</p>"},
    ]


def test_a_refused_message_raises_with_sendgrids_reason():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"errors": [{"message": "sender not verified"}]})

    with pytest.raises(EmailError, match="sender not verified"):
        client_with(handler).send("o@example.com", "s", "t", "<p>t</p>")


def test_a_client_without_a_key_is_not_configured():
    assert not EmailClient("", "a@example.com", "x").configured
    assert client_with(lambda request: httpx.Response(202)).configured


def test_a_problem_is_mailed_to_the_owner_with_a_link(db, workspace, services, settings):
    notify(
        db,
        workspace.id,
        kind="slot_skipped",
        severity="error",
        title="A slot was skipped",
        body="The review failed <twice>.",
        link="/profiles/abc",
    )
    db.commit()
    run_jobs()

    (mail,) = services.email.sent
    assert mail["to"] == settings.owner_email
    assert mail["subject"] == "A slot was skipped"
    assert "The review failed <twice>." in mail["text"]
    assert f"{settings.web_origin}/profiles/abc" in mail["text"]
    assert "The review failed &lt;twice&gt;." in mail["html"]
    assert f'href="{settings.web_origin}/profiles/abc"' in mail["html"]


def test_a_format_waiting_for_approval_is_mailed_but_plain_news_is_not(db, workspace, services):
    notify(db, workspace.id, kind="format_ready", title="A format is ready for approval")
    notify(db, workspace.id, kind="weekly_report", title="The weekly report is ready")
    notify(db, workspace.id, kind="something_else", title="Just so you know")
    db.commit()
    run_jobs()
    assert sorted(mail["subject"] for mail in services.email.sent) == [
        "A format is ready for approval",
        "The weekly report is ready",
    ]


def test_a_problem_that_is_still_open_is_mailed_once(db, workspace, services):
    for _ in range(2):
        notify(db, workspace.id, kind="x", severity="error", title="Broken", dedupe_key="k")
    db.commit()
    run_jobs()
    assert len(services.email.sent) == 1


def test_mail_goes_to_the_notify_address_when_one_is_set(
    db, workspace, services, settings, monkeypatch
):
    monkeypatch.setattr(settings, "notify_email", "alerts@example.com")
    notify(db, workspace.id, kind="x", severity="warning", title="Careful")
    db.commit()
    run_jobs()
    assert services.email.sent[0]["to"] == "alerts@example.com"


def test_no_mail_job_is_queued_when_email_is_not_configured(db, workspace, services):
    services.email.configured = False
    notify(db, workspace.id, kind="x", severity="error", title="Broken")
    db.commit()
    assert db.query(m.Job).filter_by(kind="send_notification_email").count() == 0


def test_a_failed_send_is_retried(db, workspace, services):
    services.email.fail_times = 1
    notify(db, workspace.id, kind="x", severity="error", title="Broken")
    db.commit()
    run_jobs()
    assert len(services.email.sent) == 1


def test_a_mail_job_for_a_deleted_notice_does_nothing(db, workspace, services):
    enqueue(
        db, "send_notification_email", {"notification_id": "00000000-0000-0000-0000-000000000000"}
    )
    run_jobs()
    assert services.email.sent == []
