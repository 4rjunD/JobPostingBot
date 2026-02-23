"""Gmail SMTP sender with randomized scheduling."""

import logging
import random
import smtplib
import time
from datetime import datetime, timedelta
from email.mime.text import MIMEText
from zoneinfo import ZoneInfo

from config import (
    GMAIL_ADDRESS, GMAIL_APP_PASSWORD, SENDER_NAME, SENDER_EMAIL,
    DAILY_SEND_LIMIT, SEND_START_HOUR, SEND_END_HOUR, SEND_TIMEZONE,
    MIN_DELAY_MINUTES, MAX_DELAY_MINUTES,
)
from storage.db import (
    get_queued_emails, mark_email_sent, mark_email_failed,
    get_today_send_count, get_today_fail_count, insert_email,
)

log = logging.getLogger(__name__)


def schedule_emails():
    """Assign random send times to queued emails for today."""
    tz = ZoneInfo(SEND_TIMEZONE)
    now = datetime.now(tz)

    # Only schedule on weekdays
    if now.weekday() >= 5:
        log.info("Weekend — skipping scheduling")
        return 0

    already_sent = get_today_send_count()
    remaining = DAILY_SEND_LIMIT - already_sent
    if remaining <= 0:
        log.info("Daily send limit reached")
        return 0

    emails = get_queued_emails()
    to_schedule = emails[:remaining]

    if not to_schedule:
        log.info("No emails to schedule")
        return 0

    # Generate random send times within business hours
    start = now.replace(hour=SEND_START_HOUR, minute=0, second=0, microsecond=0)
    end = now.replace(hour=SEND_END_HOUR, minute=0, second=0, microsecond=0)

    # If we're past start time, start from now + a small delay
    if now > start:
        start = now + timedelta(minutes=random.randint(2, 10))

    if start >= end:
        log.info("Past business hours — will send tomorrow")
        return 0

    # Assign times with random spacing
    current_time = start
    scheduled = 0
    from storage.db import get_conn

    for email in to_schedule:
        if current_time >= end:
            break

        conn = get_conn()
        conn.execute(
            "UPDATE emails SET scheduled_at = ? WHERE id = ?",
            (current_time.isoformat(), email["id"]),
        )
        conn.commit()
        conn.close()

        log.info(f"Scheduled email {email['id']} for {current_time.strftime('%H:%M')}")
        delay = random.randint(MIN_DELAY_MINUTES, MAX_DELAY_MINUTES)
        current_time += timedelta(minutes=delay)
        scheduled += 1

    log.info(f"Scheduled {scheduled} emails")
    return scheduled


def _send_one(to_email, subject, body):
    """Send a single email via Gmail SMTP."""
    msg = MIMEText(body, "plain")
    msg["Subject"] = subject
    msg["From"] = f"{SENDER_NAME} <{GMAIL_ADDRESS}>"
    msg["To"] = to_email
    msg["Reply-To"] = SENDER_EMAIL

    with smtplib.SMTP("smtp.gmail.com", 587) as server:
        server.starttls()
        server.login(GMAIL_ADDRESS, GMAIL_APP_PASSWORD)
        server.send_message(msg)


def send_due_emails():
    """Send all emails whose scheduled_at time has passed."""
    tz = ZoneInfo(SEND_TIMEZONE)
    now = datetime.now(tz)

    # Weekend check
    if now.weekday() >= 5:
        log.info("Weekend — not sending")
        return 0

    # Check fail count
    fails_today = get_today_fail_count()
    if fails_today >= 3:
        log.warning(f"3+ failures today ({fails_today}), stopping batch")
        return 0

    emails = get_queued_emails()
    sent = 0

    for email in emails:
        if not email["scheduled_at"]:
            continue

        scheduled = datetime.fromisoformat(email["scheduled_at"])
        if scheduled.tzinfo is None:
            scheduled = scheduled.replace(tzinfo=tz)

        if scheduled > now:
            continue

        # Re-check fail count each iteration
        if get_today_fail_count() >= 3:
            log.warning("Hit 3 failures, stopping batch")
            break

        try:
            _send_one(email["to_email"], email["subject"], email["body"])
            mark_email_sent(email["id"])
            sent += 1
            log.info(f"Sent email {email['id']} to {email['to_email']}")
        except Exception as e:
            mark_email_failed(email["id"], str(e))
            log.error(f"Failed to send email {email['id']}: {e}")

    log.info(f"Sent {sent} emails")
    return sent


def send_loop():
    """Run a loop that checks for and sends due emails every 60 seconds."""
    log.info("Starting send loop...")
    tz = ZoneInfo(SEND_TIMEZONE)

    while True:
        now = datetime.now(tz)

        # Only during business hours on weekdays
        if now.weekday() < 5 and SEND_START_HOUR <= now.hour < SEND_END_HOUR:
            sent = send_due_emails()
            if sent:
                log.info(f"Batch: sent {sent}")

        remaining = get_queued_emails()
        scheduled_remaining = [e for e in remaining if e["scheduled_at"]]
        if not scheduled_remaining:
            log.info("No more scheduled emails — exiting loop")
            break

        time.sleep(60)
