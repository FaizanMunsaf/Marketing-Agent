"""Send an email through Resend, or do a dry run (the default).

Nothing is sent unless SEND_EMAILS_ENABLED=true and RESEND_API_KEY is set.
EMAIL_REDIRECT_TO, if set, replaces the real recipient (useful for testing).
"""
import resend

from config.settings import settings


def send_email(to_email: str, subject: str, body: str) -> dict:
    recipient = settings.email_redirect_to or to_email

    if not settings.send_emails_enabled:
        return {"status": "dry_run", "to": recipient, "subject": subject, "provider_id": None}

    if not settings.resend_api_key:
        raise RuntimeError("SEND_EMAILS_ENABLED is true but RESEND_API_KEY is missing.")

    resend.api_key = settings.resend_api_key
    response = resend.Emails.send(
        {"from": settings.email_from, "to": recipient, "subject": subject, "html": body}
    )
    provider_id = response.get("id") if isinstance(response, dict) else getattr(response, "id", None)
    return {"status": "sent", "to": recipient, "subject": subject, "provider_id": provider_id}
