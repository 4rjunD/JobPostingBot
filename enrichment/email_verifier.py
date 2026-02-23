"""SMTP email verification — DNS MX lookup + SMTP RCPT TO check."""

import dns.resolver
import logging
import smtplib
import socket
import time

log = logging.getLogger(__name__)


def _get_mx_host(domain):
    """Get the primary MX record for a domain."""
    try:
        records = dns.resolver.resolve(domain, "MX")
        # Sort by priority (lowest = highest priority)
        mx_records = sorted(records, key=lambda r: r.preference)
        if mx_records:
            return str(mx_records[0].exchange).rstrip(".")
    except Exception as e:
        log.debug(f"MX lookup failed for {domain}: {e}")
    return None


def verify_email(email, timeout=10):
    """Verify an email address via SMTP.

    Returns dict with:
        valid: bool — whether the mailbox exists
        catch_all: bool — whether the domain accepts all addresses
        error: str or None
    """
    result = {"valid": False, "catch_all": False, "error": None}

    try:
        domain = email.split("@")[1]
    except IndexError:
        result["error"] = "Invalid email format"
        return result

    # Step 1: MX lookup
    mx_host = _get_mx_host(domain)
    if not mx_host:
        result["error"] = f"No MX record for {domain}"
        return result

    try:
        # Step 2: Connect to SMTP
        smtp = smtplib.SMTP(timeout=timeout)
        smtp.connect(mx_host, 25)
        smtp.helo("verify.local")
        smtp.mail("test@verify.local")

        # Step 3: RCPT TO check
        code, message = smtp.rcpt(email)

        if code == 250:
            result["valid"] = True
        elif code == 550:
            result["valid"] = False
            result["error"] = "Mailbox does not exist"
        else:
            result["error"] = f"SMTP code {code}: {message}"

        # Step 4: Check for catch-all
        # Try a random nonexistent address
        fake_code, _ = smtp.rcpt(f"zxqw9999test@{domain}")
        if fake_code == 250:
            result["catch_all"] = True
            # If catch-all, our original check isn't reliable
            # but we still accept the email
            if not result["valid"]:
                result["valid"] = True  # Accept with warning

        smtp.quit()

    except smtplib.SMTPConnectError as e:
        result["error"] = f"SMTP connect error: {e}"
    except smtplib.SMTPServerDisconnected:
        result["error"] = "SMTP server disconnected"
    except socket.timeout:
        result["error"] = "SMTP timeout"
    except Exception as e:
        result["error"] = f"SMTP error: {e}"

    return result
