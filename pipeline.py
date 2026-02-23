"""Full daily pipeline: scrape → enrich → score → find leader → find email → generate → schedule."""

import logging

from sources import linkedin_jobs, greenhouse, lever, ashby
from enrichment.company_info import enrich_companies
from enrichment.find_leader import find_leader
from enrichment.find_email import find_email
from generation.email_gen import generate_email
from sender.gmail import schedule_emails, send_due_emails, send_loop
from storage.db import (
    get_new_postings, get_unscored_companies, get_postings_for_pipeline,
    get_contacts_without_emails_queued, update_company, insert_contact,
    get_company_by_domain, insert_email, contact_exists_for_company,
)
from config import (
    ICP_MIN_EMPLOYEES, ICP_MAX_EMPLOYEES, ICP_INDUSTRIES,
    ICP_EXCLUDED_INDUSTRIES, ICP_LOCATIONS, TOOL_KEYWORDS,
)

log = logging.getLogger(__name__)


# ---------- Step 1: Scrape ----------

def step_scrape():
    """Scrape all job board sources."""
    log.info("=== Step 1: Scraping job postings ===")
    total = 0

    for source_name, source in [
        ("LinkedIn", linkedin_jobs),
        ("Greenhouse", greenhouse),
        ("Lever", lever),
        ("Ashby", ashby),
    ]:
        log.info(f"--- {source_name} ---")
        try:
            results = source.scrape()
            saved = source.save_results(results)
            total += saved
            log.info(f"{source_name}: found {len(results)}, saved {saved}")
        except Exception as e:
            log.error(f"{source_name} scraping failed: {e}")

    log.info(f"Total new postings: {total}")
    return total


# ---------- Step 2: Enrich ----------

def step_enrich():
    """Enrich company data (employee count, industry, etc.)."""
    log.info("=== Step 2: Enriching company data ===")
    return enrich_companies()


# ---------- Step 3: Score ICP ----------

def _score_company(company):
    """Score a company against ICP criteria. Returns (score, pass, fail_reason)."""
    score = 0
    reasons = []

    # Industry check (exclusion is hard fail)
    industry = (company["industry"] or "").lower()
    if industry:
        for excl in ICP_EXCLUDED_INDUSTRIES:
            if excl in industry:
                return -10, False, f"excluded industry: {industry}"

        for ind in ICP_INDUSTRIES:
            if ind in industry:
                score += 2
                break

    # Employee count
    emp = company["employee_count"]
    if emp:
        if ICP_MIN_EMPLOYEES <= emp <= ICP_MAX_EMPLOYEES:
            score += 3
        elif emp < ICP_MIN_EMPLOYEES:
            reasons.append(f"too small ({emp} employees)")
        elif emp > ICP_MAX_EMPLOYEES:
            reasons.append(f"too large ({emp} employees)")

    # Tech stack / tool usage
    tech = (company["tech_stack"] or "").lower()
    if tech:
        for tool in TOOL_KEYWORDS:
            if tool in tech:
                score += 2
                break

    # Location
    location = (company["hq_location"] or "").lower()
    if location:
        for loc in ICP_LOCATIONS:
            if loc in location:
                score += 1
                break

    # Pass threshold
    passed = score >= 5

    # If employee count unknown but everything else passes (score >= 3), still pass
    if not passed and emp is None and score >= 3:
        passed = True
        reasons.append("employee count unknown, passed on other signals")

    fail_reason = "; ".join(reasons) if reasons and not passed else None
    return score, passed, fail_reason


def step_score():
    """Score all unscored companies against ICP."""
    log.info("=== Step 3: Scoring companies against ICP ===")
    companies = get_unscored_companies()
    passed = 0

    for company in companies:
        score, icp_pass, fail_reason = _score_company(company)
        update_company(
            company["domain"],
            icp_score=score,
            icp_pass=icp_pass,
            icp_fail_reason=fail_reason,
        )
        if icp_pass:
            passed += 1
            log.info(f"PASS: {company['name']} (score {score})")
        else:
            log.info(f"FAIL: {company['name']} (score {score}, reason: {fail_reason})")

    log.info(f"ICP scoring: {passed}/{len(companies)} passed")
    return passed


# ---------- Step 4 & 5: Find leader + email ----------

def step_find_contacts():
    """Find engineering leaders and their emails for passing companies."""
    log.info("=== Step 4-5: Finding contacts ===")
    postings = get_postings_for_pipeline()
    found = 0

    for posting in postings:
        company_name = posting["co_name"]
        domain = posting["co_domain"]

        if contact_exists_for_company(domain):
            log.info(f"Already have contact at {domain}, skipping")
            continue

        # Step 4: Find the leader
        leader = find_leader(company_name, domain, posting["job_title"])
        if not leader:
            log.info(f"No leader found for {company_name}")
            continue

        # Step 5: Find their email
        email_addr, verified, found_via = find_email(
            leader["first_name"], leader["last_name"], domain
        )

        if not email_addr:
            log.info(f"No email found for {leader['first_name']} {leader['last_name']} at {domain}")
            continue

        if not verified:
            log.info(f"Email not verified for {leader['first_name']} at {domain}, skipping")
            continue

        # Get company ID
        company = get_company_by_domain(domain)
        if not company:
            continue

        insert_contact(
            company_id=company["id"],
            job_posting_id=posting["id"],
            first_name=leader["first_name"],
            last_name=leader["last_name"],
            email=email_addr,
            title=leader.get("title", posting["job_title"]),
            is_new_hire=leader.get("is_new_hire", False),
            linkedin_url=leader.get("linkedin_url"),
            email_verified=verified,
            found_via=found_via,
        )
        found += 1
        log.info(f"Found contact: {leader['first_name']} {leader['last_name']} <{email_addr}> at {company_name}")

    log.info(f"Found {found} new contacts")
    return found


# ---------- Step 6: Generate emails ----------

def step_generate():
    """Generate personalized emails for contacts that don't have one yet."""
    log.info("=== Step 6: Generating emails ===")
    contacts = get_contacts_without_emails_queued()
    generated = 0

    for contact in contacts:
        subject, body = generate_email(
            first_name=contact["first_name"],
            last_name=contact["last_name"],
            current_title=contact["title"],
            company_name=contact["company_name"],
            job_title=contact["job_title"],
            job_board=contact["job_board"],
            employee_count=contact["employee_count"],
            tech_stack=contact["tech_stack"],
            is_new_hire=bool(contact["is_new_hire"]),
        )

        if not subject or not body:
            log.warning(f"Failed to generate email for {contact['first_name']} at {contact['company_name']}")
            continue

        company = get_company_by_domain(contact["company_domain"])
        insert_email(
            contact_id=contact["id"],
            company_id=company["id"],
            job_posting_id=contact["job_posting_id"] if "job_posting_id" in contact.keys() else None,
            subject=subject,
            body=body,
            source="job_posting",
        )
        generated += 1

    log.info(f"Generated {generated} emails")
    return generated


# ---------- Step 7: Schedule + Send ----------

def step_send(dry_run=False):
    """Schedule and send emails."""
    log.info("=== Step 7: Scheduling and sending ===")

    scheduled = schedule_emails()
    log.info(f"Scheduled {scheduled} emails")

    if dry_run:
        log.info("DRY RUN — not sending")
        return 0

    return send_loop() if scheduled > 0 else 0


# ---------- Full pipeline ----------

def run_pipeline(dry_run=False):
    """Run the full daily pipeline."""
    log.info("========== DAILY PIPELINE START ==========")

    step_scrape()
    step_enrich()
    step_score()
    step_find_contacts()
    step_generate()

    if not dry_run:
        step_send()
    else:
        schedule_emails()
        log.info("DRY RUN complete — emails queued but not sent")

    log.info("========== DAILY PIPELINE COMPLETE ==========")
