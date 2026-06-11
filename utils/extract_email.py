import re

EMAIL_REGEX = r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-z]{2,}"

def extract_emails(html: str):
    return list(set(re.findall(EMAIL_REGEX, html)))


def get_best_email(llm_email, emails):
    if llm_email:
        return llm_email

    if emails:
        return emails[0]

    return None
