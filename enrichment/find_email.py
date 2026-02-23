"""Multi-method free email discovery."""

import logging
import random
import re
import time

import requests
from bs4 import BeautifulSoup
from googlesearch import search

from config import ANTHROPIC_API_KEY
from enrichment.email_verifier import verify_email
from storage.db import get_email_pattern, save_email_pattern

log = logging.getLogger(__name__)


def _generate_patterns(first_name, last_name, domain):
    """Generate common email patterns to try."""
    f = first_name.lower().strip()
    l = last_name.lower().strip()
    return [
        f"{f}.{l}@{domain}",       # john.smith@co.com (most common)
        f"{f}@{domain}",            # john@co.com
        f"{f}{l}@{domain}",         # johnsmith@co.com
        f"{f[0]}{l}@{domain}",      # jsmith@co.com
        f"{f}{l[0]}@{domain}",      # johns@co.com
        f"{f[0]}.{l}@{domain}",     # j.smith@co.com
        f"{l}.{f}@{domain}",        # smith.john@co.com
        f"{l}@{domain}",            # smith@co.com
    ]


def _apply_pattern(pattern, first_name, last_name, domain):
    """Apply a cached pattern to generate an email."""
    f = first_name.lower().strip()
    l = last_name.lower().strip()

    mapping = {
        "first.last": f"{f}.{l}@{domain}",
        "first": f"{f}@{domain}",
        "firstlast": f"{f}{l}@{domain}",
        "flast": f"{f[0]}{l}@{domain}",
        "firstl": f"{f}{l[0]}@{domain}",
        "f.last": f"{f[0]}.{l}@{domain}",
        "last.first": f"{l}.{f}@{domain}",
        "last": f"{l}@{domain}",
    }

    return mapping.get(pattern)


def _detect_pattern(email, domain):
    """Detect the naming pattern from a known email at this domain."""
    local = email.split("@")[0].lower()

    # Try to match common patterns
    # We don't know the person's name, so we infer the pattern structure
    if "." in local:
        parts = local.split(".")
        if len(parts) == 2:
            if len(parts[0]) == 1:
                return "f.last"
            if len(parts[1]) == 1:
                return "firstl"  # unlikely with dot
            return "first.last"
    elif len(local) <= 3:
        return "first"  # short, probably first name
    else:
        return "firstlast"

    return None


def method_1_google_direct(first_name, last_name, domain):
    """METHOD 1: Google search for their actual email."""
    query = f'"{first_name} {last_name}" "@{domain}"'
    log.info(f"Method 1: {query}")

    try:
        for url in search(query, num_results=5, lang="en"):
            time.sleep(random.uniform(5, 10))
            try:
                resp = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
                if resp.status_code != 200:
                    continue

                text = resp.text
                # Find emails matching the domain
                emails_found = re.findall(
                    rf"[\w.+-]+@{re.escape(domain)}",
                    text,
                    re.IGNORECASE,
                )

                for email in emails_found:
                    email = email.lower()
                    if first_name.lower() in email or last_name.lower() in email:
                        log.info(f"Method 1 found: {email}")
                        return email

            except Exception:
                continue
    except Exception as e:
        log.debug(f"Method 1 failed: {e}")

    return None


def method_2_domain_pattern(first_name, last_name, domain):
    """METHOD 2: Find ANY email at domain to learn the pattern."""
    # Check cache first
    cached = get_email_pattern(domain)
    if cached:
        email = _apply_pattern(cached["pattern"], first_name, last_name, domain)
        if email:
            log.info(f"Method 2 (cached pattern '{cached['pattern']}'): {email}")
            return email

    query = f'"@{domain}" email'
    log.info(f"Method 2: {query}")

    try:
        for url in search(query, num_results=5, lang="en"):
            time.sleep(random.uniform(5, 10))
            try:
                resp = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
                if resp.status_code != 200:
                    continue

                emails_found = re.findall(
                    rf"[\w.+-]+@{re.escape(domain)}",
                    resp.text,
                    re.IGNORECASE,
                )

                for found_email in emails_found:
                    found_email = found_email.lower()
                    # Skip generic emails
                    if found_email.split("@")[0] in ["info", "support", "hello", "team",
                                                      "hr", "jobs", "careers", "contact",
                                                      "sales", "admin", "noreply", "no-reply"]:
                        continue

                    pattern = _detect_pattern(found_email, domain)
                    if pattern:
                        save_email_pattern(domain, pattern, confidence="observed")
                        email = _apply_pattern(pattern, first_name, last_name, domain)
                        if email:
                            log.info(f"Method 2 (pattern '{pattern}'): {email}")
                            return email

            except Exception:
                continue
    except Exception as e:
        log.debug(f"Method 2 failed: {e}")

    return None


def method_3_claude_analysis(first_name, last_name, domain):
    """METHOD 3: Ask Claude to analyze company website for email pattern clues."""
    if not ANTHROPIC_API_KEY:
        return None

    # Scrape company website pages
    pages_text = ""
    for path in ["/about", "/team", "/contact", "/about-us", "/"]:
        try:
            resp = requests.get(
                f"https://{domain}{path}",
                timeout=10,
                headers={"User-Agent": "Mozilla/5.0"},
            )
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, "html.parser")
                # Remove scripts and styles
                for tag in soup(["script", "style"]):
                    tag.decompose()
                pages_text += soup.get_text(" ", strip=True)[:2000] + "\n\n"
                time.sleep(random.uniform(1, 3))
        except Exception:
            continue

    if not pages_text.strip():
        return None

    import anthropic

    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    try:
        response = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=100,
            messages=[{
                "role": "user",
                "content": f"""Based on this company website text from {domain}, what email pattern
do they most likely use? Common patterns: first.last, first, firstlast, flast, f.last

Website text:
{pages_text[:3000]}

Reply with ONLY the pattern name (e.g. "first.last") and nothing else.
If you can't determine it, reply "first.last" as default.""",
            }],
        )

        pattern = response.content[0].text.strip().lower()
        if pattern in ["first.last", "first", "firstlast", "flast", "f.last", "last.first", "firstl"]:
            save_email_pattern(domain, pattern, confidence="claude")
            email = _apply_pattern(pattern, first_name, last_name, domain)
            if email:
                log.info(f"Method 3 (Claude pattern '{pattern}'): {email}")
                return email

    except Exception as e:
        log.debug(f"Method 3 failed: {e}")

    return None


def method_4_brute_force(first_name, last_name, domain):
    """METHOD 4: Try common patterns and SMTP verify each."""
    patterns = _generate_patterns(first_name, last_name, domain)

    for email in patterns:
        log.info(f"Method 4 trying: {email}")
        result = verify_email(email)
        time.sleep(random.uniform(2, 3))

        if result["valid"]:
            # Detect and cache the pattern
            pattern = _detect_pattern(email, domain)
            if pattern:
                save_email_pattern(domain, pattern, confidence="verified")
            log.info(f"Method 4 verified: {email}")
            return email

        if result.get("catch_all"):
            # Can't verify individual emails, use most common pattern
            log.info(f"Method 4: {domain} is catch-all, using first.last")
            email = f"{first_name.lower()}.{last_name.lower()}@{domain}"
            save_email_pattern(domain, "first.last", confidence="catch_all")
            return email

    return None


def find_email(first_name, last_name, domain):
    """Run all 4 methods in order to find and verify an email address.

    Returns (email, verified, found_via) or (None, False, None).
    """
    # Method 1: Direct Google search
    email = method_1_google_direct(first_name, last_name, domain)
    if email:
        result = verify_email(email)
        if result["valid"] or result.get("catch_all"):
            return email, result["valid"], "google_direct"

    time.sleep(random.uniform(3, 6))

    # Method 2: Domain pattern discovery
    email = method_2_domain_pattern(first_name, last_name, domain)
    if email:
        result = verify_email(email)
        if result["valid"] or result.get("catch_all"):
            return email, result["valid"], "domain_pattern"

    time.sleep(random.uniform(3, 6))

    # Method 3: Claude analysis
    email = method_3_claude_analysis(first_name, last_name, domain)
    if email:
        result = verify_email(email)
        if result["valid"] or result.get("catch_all"):
            return email, result["valid"], "claude_analysis"

    time.sleep(random.uniform(2, 4))

    # Method 4: Brute force with SMTP verification
    email = method_4_brute_force(first_name, last_name, domain)
    if email:
        return email, True, "brute_force_smtp"

    return None, False, None
