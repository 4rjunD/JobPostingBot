CREATE TABLE IF NOT EXISTS job_postings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_name TEXT NOT NULL,
    company_domain TEXT,
    job_title TEXT NOT NULL,
    job_url TEXT UNIQUE,
    job_board TEXT,
    location TEXT,
    posted_date TEXT,
    discovered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS companies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    domain TEXT UNIQUE,
    employee_count INTEGER,
    industry TEXT,
    tech_stack TEXT,
    hq_location TEXT,
    icp_score INTEGER DEFAULT 0,
    icp_pass BOOLEAN DEFAULT 0,
    icp_fail_reason TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS contacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER REFERENCES companies(id),
    job_posting_id INTEGER REFERENCES job_postings(id),
    first_name TEXT,
    last_name TEXT,
    email TEXT UNIQUE,
    title TEXT,
    is_new_hire BOOLEAN DEFAULT 0,
    linkedin_url TEXT,
    email_verified BOOLEAN DEFAULT 0,
    found_via TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS email_patterns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain TEXT UNIQUE,
    pattern TEXT,
    confidence TEXT DEFAULT 'guessed',
    cached_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS emails (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    contact_id INTEGER REFERENCES contacts(id),
    company_id INTEGER REFERENCES companies(id),
    job_posting_id INTEGER REFERENCES job_postings(id),
    subject TEXT,
    body TEXT,
    status TEXT DEFAULT 'queued',
    scheduled_at TIMESTAMP,
    sent_at TIMESTAMP,
    error TEXT,
    source TEXT DEFAULT 'job_posting',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_emails_status ON emails(status);
CREATE INDEX IF NOT EXISTS idx_job_postings_url ON job_postings(job_url);
CREATE INDEX IF NOT EXISTS idx_companies_domain ON companies(domain);
CREATE INDEX IF NOT EXISTS idx_contacts_email ON contacts(email);
