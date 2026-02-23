# Job Posting Email Outreach Bot

Python CLI tool that runs daily. Scrapes job boards for engineering leadership hires at ICP companies, finds the hiring manager's email using free methods, generates a personalized cold email via Claude, and sends through Gmail SMTP with randomized spacing.

**Monthly cost: ~$9** (Claude API for ~10 emails/day. Everything else is free.)

## How It Works

1. **Scrape** — Searches Google for engineering leadership job postings on LinkedIn, Greenhouse, Lever, and Ashby
2. **Enrich** — Scrapes company websites and Crunchbase for employee count, industry, and tech stack
3. **Score** — Filters companies against your ICP (size, industry, location, tooling)
4. **Find Leader** — Identifies the hiring manager (Scenario A) or new hire (Scenario B) via Google/LinkedIn
5. **Find Email** — 4-method free email discovery: Google direct, domain pattern, Claude analysis, SMTP brute force
6. **Verify** — SMTP RCPT TO verification with catch-all detection
7. **Generate** — Claude API writes a personalized <70 word cold email
8. **Send** — Gmail SMTP with 25-75 minute random spacing during business hours

## Project Structure

```
├── main.py                 # CLI entrypoint
├── config.py               # Env vars, ICP filters
├── pipeline.py             # Full daily pipeline
├── sources/
│   ├── linkedin_jobs.py    # Scrape LinkedIn job search results
│   ├── greenhouse.py       # Scrape company Greenhouse pages
│   ├── lever.py            # Scrape company Lever pages
│   └── ashby.py            # Scrape company Ashby pages
├── enrichment/
│   ├── find_leader.py      # Google SERP to find hiring manager
│   ├── find_email.py       # Multi-method free email discovery
│   ├── email_verifier.py   # SMTP verification
│   └── company_info.py     # Scrape company size, industry, tech stack
├── generation/
│   └── email_gen.py        # Claude API email generation
├── sender/
│   └── gmail.py            # Gmail SMTP with randomized scheduling
├── storage/
│   ├── db.py               # SQLite helpers
│   └── schema.sql          # Database schema
├── logs/
├── .env.example
└── requirements.txt
```

## Setup

### Prerequisites

- Python 3.10+
- A Gmail account with an [App Password](https://myaccount.google.com/apppasswords) (requires 2FA enabled)
- An [Anthropic API key](https://console.anthropic.com/)

### Install

```bash
git clone https://github.com/4rjunD/JobPostingBot.git
cd JobPostingBot
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### Configure

```bash
cp .env.example .env
```

Edit `.env` with your credentials:

```env
ANTHROPIC_API_KEY=sk-ant-...
GMAIL_ADDRESS=yourname@gmail.com
GMAIL_APP_PASSWORD=xxxx-xxxx-xxxx-xxxx
```

All other settings have sensible defaults. See `.env.example` for the full list (ICP filters, send limits, timezone, etc.).

### Initialize Database

```bash
python3 main.py init
```

### Test With a Dry Run

```bash
python3 main.py run --dry-run
```

This scrapes, enriches, scores, finds contacts, and generates emails — but does **not** send anything. Review the output:

```bash
python3 main.py preview
```

### Go Live

```bash
python3 main.py run
```

### Set Up Daily Cron

```bash
crontab -e
```

Add this line to run every weekday at 7am:

```
0 7 * * 1-5 cd /path/to/JobPostingBot && /path/to/JobPostingBot/venv/bin/python3 main.py run >> logs/$(date +\%Y-\%m-\%d).log 2>&1
```

## CLI Commands

| Command | Description |
|---------|-------------|
| `python3 main.py run` | Full daily pipeline |
| `python3 main.py run --dry-run` | Fetch, filter, enrich, generate — don't send |
| `python3 main.py fetch` | Just scrape new job postings |
| `python3 main.py send` | Send queued emails |
| `python3 main.py preview` | Preview today's queued emails |
| `python3 main.py stats` | Stats for last 7 days |
| `python3 main.py stats --days 30` | Stats for last 30 days |
| `python3 main.py add --company "Refine" --domain "refine.dev" --title "VP Engineering" --source "linkedin"` | Manually add a company |
| `python3 main.py export --since 2026-02-01` | Export sent emails to CSV |

## Safety Rules

- **Daily cap**: Hard limit of 10 emails/day (configurable)
- **Spacing**: 25-75 minute random gaps between sends
- **Business hours only**: 8am-5pm in configured timezone
- **No weekends**: Skips Saturday and Sunday
- **Never double-contact**: One email per person, one per company — checked against DB before generating
- **14-day freshness**: Skips job postings older than 14 days
- **Google rate limiting**: 5-10 second random delay between searches
- **Verified only**: Skips any email that fails SMTP verification
- **Bounce protection**: If 3+ sends fail in one day, stops the batch

## Shared Database With Funding Round Bot

The `emails` table has a `source` column (`job_posting` or `funding_round`). To share a database between both bots, set `DB_PATH` in `.env` to a shared SQLite file path. The contacts dedup check prevents double-emailing the same person from either bot.

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `ANTHROPIC_API_KEY` | Yes | — | Claude API key |
| `GMAIL_ADDRESS` | Yes | — | Gmail address to send from |
| `GMAIL_APP_PASSWORD` | Yes | — | Gmail app password |
| `GITHUB_TOKEN` | No | — | Optional, for repo enrichment |
| `DAILY_SEND_LIMIT` | No | 10 | Max emails per day |
| `SEND_START_HOUR` | No | 8 | Business hours start |
| `SEND_END_HOUR` | No | 17 | Business hours end |
| `SEND_TIMEZONE` | No | America/New_York | Timezone for scheduling |
| `MIN_DELAY_MINUTES` | No | 25 | Min gap between emails |
| `MAX_DELAY_MINUTES` | No | 75 | Max gap between emails |
| `ICP_MIN_EMPLOYEES` | No | 50 | Min company size |
| `ICP_MAX_EMPLOYEES` | No | 1000 | Max company size |
| `ICP_INDUSTRIES` | No | saas,software,fintech,... | Target industries (comma-separated) |
| `ICP_EXCLUDED_INDUSTRIES` | No | biotech,pharma,... | Excluded industries |
| `ICP_LOCATIONS` | No | us,canada,uk,eu,remote | Target locations |
| `SENDER_NAME` | No | Rishi Y. | Name shown in email |
| `SENDER_EMAIL` | No | yedavallirishi@gmail.com | Reply-to address |
| `DB_PATH` | No | storage/data.db | SQLite database path |
