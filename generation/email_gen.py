"""Generate personalized cold emails via Claude API."""

import logging
import re

import anthropic

from config import ANTHROPIC_API_KEY, SENDER_NAME

log = logging.getLogger(__name__)


def generate_email(first_name, last_name, current_title, company_name, job_title,
                   job_board, employee_count, tech_stack, is_new_hire):
    """Generate a personalized cold email using Claude.

    Returns (subject, body) or (None, None) on failure.
    """
    if not ANTHROPIC_API_KEY:
        log.error("ANTHROPIC_API_KEY not set")
        return None, None

    prompt = f"""You are writing a short cold email. The recipient's company
is hiring an engineering leadership role, which signals they're scaling
and need visibility into their team.

CONTEXT:
- Recipient: {first_name} {last_name}, {current_title} at {company_name}
- Job posting: {job_title} (posted on {job_board})
- Company size: {employee_count or "unknown"} employees
- Tech stack: {tech_stack or "unknown"}
- Is new hire: {is_new_hire} (True = they just started this role)

IF THEY ARE A NEW HIRE, use this angle:
"Starting a new eng leadership role is like inheriting a codebase with
no documentation. You need to understand where work gets stuck, who's
overloaded, and which sprints are at risk — fast. We can give you that
picture in 48 hours."

IF THEY ARE THE HIRING MANAGER (not new hire), use this angle:
"Scaling an engineering team is where most ops break down. The stuff
that worked at 15 engineers stops working at 30. PR queues explode,
sprint predictability drops, and meetings multiply. We run free health
audits that show you exactly where the cracks are forming."

RULES:
- Under 70 words body. Count them.
- Plain text. No bullets, no bold, no HTML.
- Short paragraphs (1-2 sentences each).
- CTA: "Worth a quick look?" or "Want me to send what we found?"
  NOT a calendly link. NOT "hop on a call."
- Sign off with just "{SENDER_NAME}" — no title, no company, no signature.
- Do NOT mention NexFlow by name.
- Do NOT use: "AI-powered", "single pane of glass", "employee monitoring",
  "I'd love to", "excited to", "reaching out because"
- Do NOT claim existing customers.

SUBJECT LINE:
- Lowercase, 2-5 words
- Reference the company or role
- Examples: "{company_name.lower()} eng team", "the new {job_title.lower()} role",
  "{first_name.lower()} — quick question"

OUTPUT FORMAT:
SUBJECT: <subject>
BODY: <body>"""

    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    try:
        response = client.messages.create(
            model="claude-sonnet-4-6-20250514",
            max_tokens=300,
            messages=[{"role": "user", "content": prompt}],
        )

        text = response.content[0].text.strip()

        # Parse subject and body
        subject_match = re.search(r"SUBJECT:\s*(.+?)(?:\n|$)", text)
        body_match = re.search(r"BODY:\s*(.+)", text, re.DOTALL)

        if not subject_match or not body_match:
            log.error(f"Failed to parse Claude response:\n{text}")
            return None, None

        subject = subject_match.group(1).strip()
        body = body_match.group(1).strip()

        # Validation
        word_count = len(body.split())
        if word_count > 100:
            log.warning(f"Email too long ({word_count} words), but using anyway")

        log.info(f"Generated email for {first_name} at {company_name}: '{subject}' ({word_count} words)")
        return subject, body

    except Exception as e:
        log.error(f"Claude API error: {e}")
        return None, None
