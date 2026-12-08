
from ds.extractor.email import generate_email
from utils.send_email import send_email

def email_node(state):
    email = generate_email(
        state["company"],
        state["insights"].pain_points,
        state["insights"].opportunities
    )

    state["email"] = email
    print("Generated Email =", email)
    return state

def send_node(state):
    print("Sending Email =", state["email"])
    # Sends only when SEND_EMAILS_ENABLED=true; otherwise a dry run.
    result = send_email(
        to_email=state.get("email_to") or "lead@example.com",
        subject=state["email"].subject,
        body=state["email"].body
    )

    state["status"] = result.get("status", "sent")
    return state
