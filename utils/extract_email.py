import re
from urllib.parse import urlparse

EMAIL_REGEX = r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"

# file names like logo@2x.png look like emails to the regex
_JUNK_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".css", ".js")
_PREFERRED_PREFIXES = ("hello", "contact", "info", "sales", "team", "support")


def extract_emails(html: str) -> list[str]:
    found = {e.strip(".").lower() for e in re.findall(EMAIL_REGEX, html or "")}
    return sorted(e for e in found if not e.endswith(_JUNK_SUFFIXES))


def rank_emails(emails: list[str], website: str | None = None) -> list[str]:
    """Same-domain addresses first, then common contact inboxes."""
    domain = ""
    if website:
        domain = (urlparse(website).hostname or "").removeprefix("www.")

    def key(email: str):
        local, _, host = email.partition("@")
        same_domain = bool(domain) and host.endswith(domain)
        return (not same_domain, not local.startswith(_PREFERRED_PREFIXES), email)

    return sorted(emails, key=key)


def get_best_email(llm_email, emails):
    if llm_email:
        return llm_email

    if emails:
        return emails[0]

    return None
