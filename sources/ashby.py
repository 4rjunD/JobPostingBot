"""Scrape Ashby job board postings via Google search."""

import logging
import random
import time
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from googlesearch import search

from config import JOB_TITLES
from storage.db import posting_exists, insert_posting, insert_company, company_exists

log = logging.getLogger(__name__)

SITE = "site:jobs.ashbyhq.com"


def _extract_company_from_url(url):
    """Extract company slug from ashby URL: jobs.ashbyhq.com/{company}/..."""
    parsed = urlparse(url)
    parts = parsed.path.strip("/").split("/")
    if parts:
        return parts[0]
    return None


def _scrape_job_page(url):
    """Fetch an Ashby job page and extract details."""
    try:
        resp = requests.get(url, timeout=15, headers={"User-Agent": "Mozilla/5.0"})
        if resp.status_code != 200:
            return {}

        soup = BeautifulSoup(resp.text, "html.parser")
        info = {}

        title_el = soup.select_one("h1") or soup.select_one("[class*='title']")
        if title_el:
            info["job_title"] = title_el.get_text(strip=True)

        location_el = soup.select_one("[class*='location']")
        if location_el:
            info["location"] = location_el.get_text(strip=True)

        body = soup.get_text(" ", strip=True).lower()
        tech = []
        for kw in ["python", "react", "typescript", "javascript", "aws", "gcp", "azure",
                    "kubernetes", "docker", "go", "rust", "java", "node", "rails", "django",
                    "postgres", "mysql", "redis", "kafka", "terraform", "datadog"]:
            if kw in body:
                tech.append(kw)
        if tech:
            info["tech_stack"] = ",".join(tech)

        return info
    except Exception as e:
        log.debug(f"Failed to scrape {url}: {e}")
        return {}


def scrape():
    """Search Google for Ashby engineering leadership postings."""
    results = []
    title_query = " OR ".join(f'"{t}"' for t in JOB_TITLES)
    query = f'{SITE} {title_query}'

    log.info(f"Searching: {query}")

    try:
        for url in search(query, num_results=30, lang="en"):
            time.sleep(random.uniform(5, 10))

            clean_url = url.split("?")[0]
            if posting_exists(clean_url):
                continue

            company_slug = _extract_company_from_url(url)
            if not company_slug:
                continue

            company_name = company_slug.replace("-", " ").title()
            domain = f"{company_slug}.com"

            page_info = _scrape_job_page(url)
            time.sleep(random.uniform(2, 5))

            results.append({
                "company_name": company_name,
                "company_domain": domain,
                "job_title": page_info.get("job_title", "Engineering Leadership"),
                "job_url": clean_url,
                "job_board": "ashby",
                "location": page_info.get("location"),
                "tech_stack": page_info.get("tech_stack"),
            })

            log.info(f"Found: {company_name} - {page_info.get('job_title', 'N/A')}")

    except Exception as e:
        log.error(f"Ashby search failed: {e}")

    return results


def save_results(results):
    saved = 0
    for r in results:
        if posting_exists(r["job_url"]):
            continue

        insert_posting(
            company_name=r["company_name"],
            company_domain=r["company_domain"],
            job_title=r["job_title"],
            job_url=r["job_url"],
            job_board=r["job_board"],
            location=r.get("location"),
            posted_date=None,
        )

        if r["company_domain"] and not company_exists(r["company_domain"]):
            insert_company(
                name=r["company_name"],
                domain=r["company_domain"],
                tech_stack=r.get("tech_stack"),
            )

        saved += 1

    log.info(f"Saved {saved} Ashby postings")
    return saved
