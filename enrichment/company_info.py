"""Enrich company data: employee count, industry, tech stack, location."""

import logging
import random
import re
import time

import requests
from bs4 import BeautifulSoup
from googlesearch import search

from storage.db import get_unenriched_companies, update_company

log = logging.getLogger(__name__)


def _search_employee_count(company_name):
    """Google search for company employee count."""
    try:
        query = f'"{company_name}" company employees site:linkedin.com'
        for result in search(query, num_results=5, lang="en"):
            time.sleep(random.uniform(5, 10))
            # LinkedIn company pages sometimes show employee count in snippet
            # We can't parse LinkedIn directly, but Google snippets sometimes contain it
            break
    except Exception:
        pass

    # Try crunchbase
    try:
        query = f'"{company_name}" crunchbase employees'
        for url in search(query, num_results=3, lang="en"):
            time.sleep(random.uniform(5, 10))
            if "crunchbase.com" in url:
                return _scrape_crunchbase_count(url)
    except Exception:
        pass

    return None


def _scrape_crunchbase_count(url):
    """Try to get employee count from Crunchbase page."""
    try:
        resp = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
        if resp.status_code != 200:
            return None

        text = resp.text.lower()
        # Look for patterns like "51-100 employees", "101-250 employees"
        match = re.search(r"(\d+)[\s-]+(\d+)\s*employees", text)
        if match:
            low, high = int(match.group(1)), int(match.group(2))
            return (low + high) // 2

        match = re.search(r"(\d+)\+?\s*employees", text)
        if match:
            return int(match.group(1))

    except Exception as e:
        log.debug(f"Crunchbase scrape failed: {e}")

    return None


def _scrape_about_page(domain):
    """Scrape company's about page for info."""
    info = {}

    for path in ["/about", "/about-us", "/company", "/team"]:
        try:
            resp = requests.get(
                f"https://{domain}{path}",
                timeout=10,
                headers={"User-Agent": "Mozilla/5.0"},
                allow_redirects=True,
            )
            if resp.status_code != 200:
                continue

            soup = BeautifulSoup(resp.text, "html.parser")
            text = soup.get_text(" ", strip=True).lower()

            # Team size mentions
            size_match = re.search(r"team of (\d+)", text)
            if size_match:
                info["employee_count"] = int(size_match.group(1))

            size_match2 = re.search(r"(\d+)\+?\s*(?:employees|team members|people)", text)
            if size_match2 and "employee_count" not in info:
                info["employee_count"] = int(size_match2.group(1))

            # Industry keywords
            industry_keywords = {
                "saas": ["saas", "software as a service"],
                "fintech": ["fintech", "financial technology", "payments", "banking"],
                "healthtech": ["healthtech", "health tech", "healthcare technology", "digital health"],
                "devtools": ["developer tools", "devtools", "developer platform", "developer experience"],
                "ai": ["artificial intelligence", "machine learning", "ai platform", "ml platform"],
                "cloud": ["cloud platform", "cloud infrastructure", "cloud computing"],
                "data": ["data platform", "data infrastructure", "analytics platform"],
                "software": ["software company", "software platform"],
            }

            for industry, keywords in industry_keywords.items():
                if any(kw in text for kw in keywords):
                    info["industry"] = industry
                    break

            if info:
                return info

        except Exception:
            continue

    return info


def _extract_info_from_job_description(posting):
    """Extract company info from the job description text."""
    info = {}
    # If we have tech_stack from the scraper, it's already in the company record
    # Look for team size mentions
    if posting.get("job_title"):
        title_lower = posting["job_title"].lower()
        if any(t in title_lower for t in ["vp", "vice president", "director"]):
            info["seniority"] = "director+"

    return info


def enrich_companies():
    """Enrich all companies missing employee count."""
    companies = get_unenriched_companies()
    enriched = 0

    for company in companies:
        name = company["name"]
        domain = company["domain"]
        log.info(f"Enriching: {name} ({domain})")

        updates = {}

        # Try about page first (fastest, no Google search needed)
        if domain:
            about_info = _scrape_about_page(domain)
            time.sleep(random.uniform(2, 4))
            updates.update(about_info)

        # If no employee count yet, try Google
        if "employee_count" not in updates:
            count = _search_employee_count(name)
            if count:
                updates["employee_count"] = count

        if updates:
            update_company(domain, **updates)
            enriched += 1
            log.info(f"Enriched {name}: {updates}")

        time.sleep(random.uniform(3, 6))

    log.info(f"Enriched {enriched}/{len(companies)} companies")
    return enriched
