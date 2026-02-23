#!/usr/bin/env python3
"""CLI entrypoint for job posting email outreach tool."""

import csv
import io
import logging
import os
import sys

import click

# Ensure project root is on the path
sys.path.insert(0, os.path.dirname(__file__))

from storage.db import init_db, get_stats, get_queued_emails, export_sent_emails, insert_posting, insert_company
from config import DB_PATH


def _setup_logging(verbose=False):
    level = logging.DEBUG if verbose else logging.INFO
    os.makedirs(os.path.join(os.path.dirname(__file__), "logs"), exist_ok=True)

    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(),
        ],
    )


@click.group()
@click.option("--verbose", "-v", is_flag=True, help="Enable debug logging")
def cli(verbose):
    """Job Posting Email Outreach Tool"""
    _setup_logging(verbose)


@cli.command()
def init():
    """Initialize the database."""
    init_db()
    click.echo("Database initialized.")


@cli.command()
@click.option("--dry-run", is_flag=True, help="Fetch and generate but don't send")
def run(dry_run):
    """Run the full daily pipeline."""
    from pipeline import run_pipeline
    init_db()
    run_pipeline(dry_run=dry_run)


@cli.command()
def fetch():
    """Scrape new job postings from all sources."""
    from pipeline import step_scrape
    init_db()
    step_scrape()


@cli.command()
def send():
    """Send queued emails."""
    from sender.gmail import schedule_emails, send_loop
    init_db()
    schedule_emails()
    send_loop()


@cli.command()
def preview():
    """Preview today's queued emails."""
    init_db()
    emails = get_queued_emails()

    if not emails:
        click.echo("No queued emails.")
        return

    for i, email in enumerate(emails, 1):
        click.echo(f"\n{'='*60}")
        click.echo(f"Email {i}/{len(emails)}")
        click.echo(f"To: {email['first_name']} {email['last_name']} <{email['to_email']}>")
        click.echo(f"Company: {email['company_name']}")
        click.echo(f"Subject: {email['subject']}")
        click.echo(f"Scheduled: {email['scheduled_at'] or 'not yet'}")
        click.echo(f"---")
        click.echo(email["body"])
        click.echo(f"{'='*60}")


@cli.command()
@click.option("--days", default=7, help="Number of days to show stats for")
def stats(days):
    """Show stats for the last N days."""
    init_db()
    s = get_stats(days)

    click.echo(f"\n--- Stats (last {days} days) ---")
    click.echo(f"Job postings discovered: {s['postings']}")
    click.echo(f"Companies found:         {s['companies']}")
    click.echo(f"ICP passes:              {s['icp_pass']}")
    click.echo(f"Contacts found:          {s['contacts']}")
    click.echo(f"Emails sent:             {s['sent']}")
    click.echo(f"Emails failed:           {s['failed']}")
    click.echo(f"Emails queued:           {s['queued']}")


@cli.command()
@click.option("--company", required=True, help="Company name")
@click.option("--domain", required=True, help="Company domain")
@click.option("--title", default="VP Engineering", help="Job title")
@click.option("--source", default="manual", help="Source identifier")
def add(company, domain, title, source):
    """Manually add a company and job posting."""
    init_db()

    insert_company(name=company, domain=domain)
    insert_posting(
        company_name=company,
        company_domain=domain,
        job_title=title,
        job_url=f"manual://{domain}/{title.replace(' ', '-').lower()}",
        job_board=source,
        location=None,
        posted_date=None,
    )

    click.echo(f"Added {company} ({domain}) — {title}")


@cli.command()
@click.option("--since", required=True, help="Export sent emails since date (YYYY-MM-DD)")
def export(since):
    """Export sent emails to CSV."""
    init_db()
    rows = export_sent_emails(since)

    if not rows:
        click.echo("No sent emails found.")
        return

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["sent_at", "first_name", "last_name", "email", "title", "company", "subject", "body"])

    for row in rows:
        writer.writerow([row["sent_at"], row["first_name"], row["last_name"],
                         row["email"], row["title"], row["company"],
                         row["subject"], row["body"]])

    filename = f"export_{since}.csv"
    with open(filename, "w") as f:
        f.write(output.getvalue())

    click.echo(f"Exported {len(rows)} emails to {filename}")


if __name__ == "__main__":
    cli()
