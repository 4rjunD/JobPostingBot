"""Scrape LinkedIn job postings via Google search results (no login required)."""

import logging
import random
import re
import time
from urllib.parse import urlparse

from googlesearch import search

from config import JOB_TITLES
from storage.db import posting_exists, insert_posting, insert_company, company_exists

log = logging.getLogger(__name__)

SITE = "site:linkedin.com/jobs"


def _extract_company_domain_from_url(url):
    """LinkedIn job URLs don't directly contain company domain, return None."""
    return None


def _parse_result(url, title_text):
    """Parse a Google result for LinkedIn jobs."""
    if "/jobs/view/" not in url and "/jobs/" not in url:
        return None

    # Google result titles often look like:
    # "VP Engineering - CompanyName | LinkedIn"
    # "CompanyName hiring VP Engineering in Location | LinkedIn"
    company_name = None
    job_title = None
    location = None

    title_text = title_text.replace(" | LinkedIn", "").strip()

    hiring_match = re.match(r"^(.+?)\s+hiring\s+(.+?)(?:\s+in\s+(.+))?$", title_text, re.IGNORECASE)
    if hiring_match:
        company_name = hiring_match.group(1).strip()
        job_title = hiring_match.group(2).strip()
        location = hiring_match.group(3).strip() if hiring_match.group(3) else None
    else:
        dash_match = re.match(r"^(.+?)\s*[-–—]\s*(.+)$", title_text)
        if dash_match:
            job_title = dash_match.group(1).strip()
            company_name = dash_match.group(2).strip()

    if not company_name or not job_title:
        return None

    return {
        "company_name": company_name,
        "job_title": job_title,
        "job_url": url.split("?")[0],
        "location": location,
        "job_board": "linkedin",
    }


def scrape():
    """Search Google for LinkedIn engineering leadership job postings."""
    results = []
    title_query = " OR ".join(f'"{t}"' for t in JOB_TITLES)
    query = f'{SITE} {title_query}'

    log.info(f"Searching: {query}")

    try:
        for url in search(query, num_results=30, lang="en"):
            time.sleep(random.uniform(5, 10))

            if posting_exists(url.split("?")[0]):
                log.debug(f"Already seen: {url}")
                continue

            parsed = _parse_result(url, url)
            if not parsed:
                continue

            results.append(parsed)
            log.info(f"Found: {parsed['company_name']} - {parsed['job_title']}")

    except Exception as e:
        log.error(f"LinkedIn search failed: {e}")

    return results


def save_results(results):
    """Insert scraped results into DB."""
    saved = 0
    for r in results:
        if posting_exists(r["job_url"]):
            continue

        domain = None
        insert_posting(
            company_name=r["company_name"],
            company_domain=domain,
            job_title=r["job_title"],
            job_url=r["job_url"],
            job_board=r["job_board"],
            location=r.get("location"),
            posted_date=None,
        )

        if domain and not company_exists(domain):
            insert_company(name=r["company_name"], domain=domain)

        saved += 1

    log.info(f"Saved {saved} LinkedIn postings")
    return saved
