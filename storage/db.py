import sqlite3
import os
from config import DB_PATH, SCHEMA_PATH


def get_conn():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    conn = get_conn()
    with open(SCHEMA_PATH) as f:
        conn.executescript(f.read())
    conn.close()
    print(f"Database initialized at {DB_PATH}")


# --------------- job_postings ---------------

def posting_exists(job_url):
    conn = get_conn()
    row = conn.execute("SELECT 1 FROM job_postings WHERE job_url = ?", (job_url,)).fetchone()
    conn.close()
    return row is not None


def insert_posting(company_name, company_domain, job_title, job_url, job_board, location, posted_date):
    conn = get_conn()
    try:
        conn.execute(
            """INSERT OR IGNORE INTO job_postings
               (company_name, company_domain, job_title, job_url, job_board, location, posted_date)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (company_name, company_domain, job_title, job_url, job_board, location, posted_date),
        )
        conn.commit()
    finally:
        conn.close()


def get_new_postings(limit=50):
    """Get postings whose company hasn't been enriched yet."""
    conn = get_conn()
    rows = conn.execute(
        """SELECT jp.* FROM job_postings jp
           LEFT JOIN companies c ON jp.company_domain = c.domain
           WHERE c.id IS NULL
           ORDER BY jp.discovered_at DESC LIMIT ?""",
        (limit,),
    ).fetchall()
    conn.close()
    return rows


def get_postings_for_pipeline():
    """Get postings with passing ICP companies that don't have contacts yet."""
    conn = get_conn()
    rows = conn.execute(
        """SELECT jp.*, c.id as company_id, c.name as co_name, c.domain as co_domain,
                  c.employee_count, c.tech_stack, c.industry
           FROM job_postings jp
           JOIN companies c ON jp.company_domain = c.domain
           LEFT JOIN contacts ct ON ct.job_posting_id = jp.id
           WHERE c.icp_pass = 1 AND ct.id IS NULL
           ORDER BY jp.discovered_at DESC""",
    ).fetchall()
    conn.close()
    return rows


# --------------- companies ---------------

def company_exists(domain):
    conn = get_conn()
    row = conn.execute("SELECT 1 FROM companies WHERE domain = ?", (domain,)).fetchone()
    conn.close()
    return row is not None


def insert_company(name, domain, employee_count=None, industry=None, tech_stack=None, hq_location=None):
    conn = get_conn()
    try:
        conn.execute(
            """INSERT OR IGNORE INTO companies (name, domain, employee_count, industry, tech_stack, hq_location)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (name, domain, employee_count, industry, tech_stack, hq_location),
        )
        conn.commit()
    finally:
        conn.close()


def update_company(domain, **kwargs):
    conn = get_conn()
    sets = ", ".join(f"{k} = ?" for k in kwargs)
    vals = list(kwargs.values()) + [domain]
    conn.execute(f"UPDATE companies SET {sets} WHERE domain = ?", vals)
    conn.commit()
    conn.close()


def get_unenriched_companies(limit=20):
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM companies WHERE employee_count IS NULL LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return rows


def get_unscored_companies(limit=50):
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM companies WHERE icp_score = 0 LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return rows


def get_company_by_domain(domain):
    conn = get_conn()
    row = conn.execute("SELECT * FROM companies WHERE domain = ?", (domain,)).fetchone()
    conn.close()
    return row


# --------------- contacts ---------------

def contact_exists_for_company(domain):
    """Check if we already have a contact at this company domain (from any bot)."""
    conn = get_conn()
    row = conn.execute(
        """SELECT 1 FROM contacts ct
           JOIN companies c ON ct.company_id = c.id
           WHERE c.domain = ?""",
        (domain,),
    ).fetchone()
    conn.close()
    return row is not None


def contact_email_exists(email):
    conn = get_conn()
    row = conn.execute("SELECT 1 FROM contacts WHERE email = ?", (email,)).fetchone()
    conn.close()
    return row is not None


def insert_contact(company_id, job_posting_id, first_name, last_name, email, title,
                   is_new_hire=False, linkedin_url=None, email_verified=False, found_via=None):
    conn = get_conn()
    try:
        conn.execute(
            """INSERT OR IGNORE INTO contacts
               (company_id, job_posting_id, first_name, last_name, email, title,
                is_new_hire, linkedin_url, email_verified, found_via)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (company_id, job_posting_id, first_name, last_name, email, title,
             is_new_hire, linkedin_url, email_verified, found_via),
        )
        conn.commit()
    finally:
        conn.close()


def get_contacts_without_emails_queued():
    """Contacts that have verified emails but no email has been queued yet."""
    conn = get_conn()
    rows = conn.execute(
        """SELECT ct.*, c.name as company_name, c.domain as company_domain,
                  c.employee_count, c.tech_stack, c.industry,
                  jp.job_title, jp.job_board, jp.job_url
           FROM contacts ct
           JOIN companies c ON ct.company_id = c.id
           JOIN job_postings jp ON ct.job_posting_id = jp.id
           LEFT JOIN emails e ON e.contact_id = ct.id
           WHERE ct.email_verified = 1 AND e.id IS NULL""",
    ).fetchall()
    conn.close()
    return rows


# --------------- email_patterns ---------------

def get_email_pattern(domain):
    conn = get_conn()
    row = conn.execute("SELECT pattern, confidence FROM email_patterns WHERE domain = ?", (domain,)).fetchone()
    conn.close()
    return row


def save_email_pattern(domain, pattern, confidence="guessed"):
    conn = get_conn()
    conn.execute(
        """INSERT OR REPLACE INTO email_patterns (domain, pattern, confidence, cached_at)
           VALUES (?, ?, ?, CURRENT_TIMESTAMP)""",
        (domain, pattern, confidence),
    )
    conn.commit()
    conn.close()


# --------------- emails ---------------

def insert_email(contact_id, company_id, job_posting_id, subject, body, scheduled_at=None,
                 source="job_posting"):
    conn = get_conn()
    conn.execute(
        """INSERT INTO emails (contact_id, company_id, job_posting_id, subject, body,
                               scheduled_at, source)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (contact_id, company_id, job_posting_id, subject, body, scheduled_at, source),
    )
    conn.commit()
    conn.close()


def get_queued_emails():
    conn = get_conn()
    rows = conn.execute(
        """SELECT e.*, ct.first_name, ct.last_name, ct.email as to_email,
                  c.name as company_name
           FROM emails e
           JOIN contacts ct ON e.contact_id = ct.id
           JOIN companies c ON e.company_id = c.id
           WHERE e.status = 'queued'
           ORDER BY e.scheduled_at ASC""",
    ).fetchall()
    conn.close()
    return rows


def mark_email_sent(email_id):
    conn = get_conn()
    conn.execute(
        "UPDATE emails SET status = 'sent', sent_at = CURRENT_TIMESTAMP WHERE id = ?",
        (email_id,),
    )
    conn.commit()
    conn.close()


def mark_email_failed(email_id, error):
    conn = get_conn()
    conn.execute(
        "UPDATE emails SET status = 'failed', error = ? WHERE id = ?",
        (error, email_id),
    )
    conn.commit()
    conn.close()


def get_today_send_count():
    conn = get_conn()
    row = conn.execute(
        "SELECT COUNT(*) as cnt FROM emails WHERE DATE(sent_at) = DATE('now') AND status = 'sent'"
    ).fetchone()
    conn.close()
    return row["cnt"]


def get_today_fail_count():
    conn = get_conn()
    row = conn.execute(
        "SELECT COUNT(*) as cnt FROM emails WHERE DATE(sent_at) = DATE('now') AND status = 'failed'"
    ).fetchone()
    conn.close()
    return row["cnt"]


def get_stats(days=7):
    conn = get_conn()
    stats = {}
    stats["postings"] = conn.execute(
        "SELECT COUNT(*) as cnt FROM job_postings WHERE discovered_at >= DATE('now', ?)",
        (f"-{days} days",),
    ).fetchone()["cnt"]
    stats["companies"] = conn.execute(
        "SELECT COUNT(*) as cnt FROM companies WHERE created_at >= DATE('now', ?)",
        (f"-{days} days",),
    ).fetchone()["cnt"]
    stats["icp_pass"] = conn.execute(
        "SELECT COUNT(*) as cnt FROM companies WHERE icp_pass = 1 AND created_at >= DATE('now', ?)",
        (f"-{days} days",),
    ).fetchone()["cnt"]
    stats["contacts"] = conn.execute(
        "SELECT COUNT(*) as cnt FROM contacts WHERE created_at >= DATE('now', ?)",
        (f"-{days} days",),
    ).fetchone()["cnt"]
    stats["sent"] = conn.execute(
        "SELECT COUNT(*) as cnt FROM emails WHERE status = 'sent' AND sent_at >= DATE('now', ?)",
        (f"-{days} days",),
    ).fetchone()["cnt"]
    stats["failed"] = conn.execute(
        "SELECT COUNT(*) as cnt FROM emails WHERE status = 'failed' AND created_at >= DATE('now', ?)",
        (f"-{days} days",),
    ).fetchone()["cnt"]
    stats["queued"] = conn.execute(
        "SELECT COUNT(*) as cnt FROM emails WHERE status = 'queued'"
    ).fetchone()["cnt"]
    conn.close()
    return stats


def export_sent_emails(since):
    conn = get_conn()
    rows = conn.execute(
        """SELECT e.sent_at, ct.first_name, ct.last_name, ct.email, ct.title,
                  c.name as company, e.subject, e.body
           FROM emails e
           JOIN contacts ct ON e.contact_id = ct.id
           JOIN companies c ON e.company_id = c.id
           WHERE e.status = 'sent' AND e.sent_at >= ?
           ORDER BY e.sent_at ASC""",
        (since,),
    ).fetchall()
    conn.close()
    return rows
