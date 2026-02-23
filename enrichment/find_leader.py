"""Find the engineering leader to email — Scenario A (hiring manager) or B (new hire)."""

import logging
import random
import re
import time
from datetime import datetime

from googlesearch import search

from storage.db import contact_exists_for_company

log = logging.getLogger(__name__)


def _parse_linkedin_snippet(url, snippet_text=""):
    """Try to extract name and title from a LinkedIn profile URL/snippet."""
    # LinkedIn URLs: linkedin.com/in/first-last-...
    match = re.search(r"linkedin\.com/in/([\w-]+)", url)
    if not match:
        return None

    slug = match.group(1)
    # Remove trailing hash/numbers
    parts = re.split(r"-[a-f0-9]{6,}$", slug)[0].split("-")

    if len(parts) < 2:
        return None

    first_name = parts[0].capitalize()
    last_name = parts[1].capitalize()

    return {
        "first_name": first_name,
        "last_name": last_name,
        "linkedin_url": url.split("?")[0],
    }


def _search_new_hire(company_name):
    """Scenario B: Find someone who just started in an eng leadership role."""
    current_year = datetime.now().year
    query = f'"{company_name}" "VP Engineering" OR "Head of Engineering" OR "Director of Engineering" started {current_year} site:linkedin.com'

    log.info(f"Scenario B search: {query}")

    try:
        for url in search(query, num_results=5, lang="en"):
            time.sleep(random.uniform(5, 10))
            if "linkedin.com/in/" in url:
                person = _parse_linkedin_snippet(url)
                if person:
                    person["is_new_hire"] = True
                    person["found_via"] = "google_scenario_b"
                    log.info(f"Scenario B hit: {person['first_name']} {person['last_name']}")
                    return person
    except Exception as e:
        log.debug(f"Scenario B search failed: {e}")

    return None


def _search_hiring_manager(company_name):
    """Scenario A: Find the current eng leader (hiring manager)."""
    query = f'"{company_name}" "VP Engineering" OR "Head of Engineering" OR "CTO" site:linkedin.com'

    log.info(f"Scenario A search: {query}")

    try:
        for url in search(query, num_results=5, lang="en"):
            time.sleep(random.uniform(5, 10))
            if "linkedin.com/in/" in url:
                person = _parse_linkedin_snippet(url)
                if person:
                    person["is_new_hire"] = False
                    person["found_via"] = "google_scenario_a"
                    log.info(f"Scenario A hit: {person['first_name']} {person['last_name']}")
                    return person
    except Exception as e:
        log.debug(f"Scenario A search failed: {e}")

    return None


def find_leader(company_name, company_domain, job_title):
    """Find the right person to email at this company.

    Priority: Scenario B (new hire) first, then Scenario A (hiring manager).
    Returns dict with first_name, last_name, title, linkedin_url, is_new_hire, found_via
    or None if nobody found.
    """
    # Check if we already have a contact at this company
    if contact_exists_for_company(company_domain):
        log.info(f"Already have contact at {company_domain}, skipping")
        return None

    # Try Scenario B first (new hire — higher conversion)
    person = _search_new_hire(company_name)

    if not person:
        time.sleep(random.uniform(3, 6))
        # Fall back to Scenario A (hiring manager)
        person = _search_hiring_manager(company_name)

    if person:
        # Set title based on the job posting title
        person["title"] = job_title
        return person

    log.info(f"No leader found for {company_name}")
    return None
