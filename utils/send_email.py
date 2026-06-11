from config.settings import api_key
import resend

resend.api_key = api_key

def send_email(to_email, subject, body):
    r = resend.Emails.send({
    "from": "AI Agent <onboarding@resend.dev>",
    "to": to_email,
    "subject": subject,
    "html": body
    })

    return r
