"""
Automated Cold-Outreach Pipeline
Usage:  python pipeline.py <seed_domain> [--dry-run] [--yes] [--verbose]

  seed_domain   A company domain you already know is a strong customer.
  --dry-run     Run all stages but skip actual email sending.
  --yes         Skip the safety checkpoint (auto-confirm).
  --verbose     Print debug-level logs from the HTTP layer.

Example:
  python pipeline.py stripe.com
"""

import argparse
import csv
import io
import json
import os
import sys
from datetime import datetime
from typing import List

# Force UTF-8 output on Windows so rich unicode characters render correctly
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
from rich.table import Table
from rich import box
from config import config
from models import Contact, SendResult
from utils.logger import setup_logging
from stages.ocean import find_lookalikes
from stages.prospeo import find_decision_makers
from stages.eazyreach import resolve_emails

if config.EMAIL_PROVIDER == "resend":
    from stages.resend_email import send_outreach
else:
    from stages.brevo import send_outreach
console = Console()
def _banner() -> None:
    console.print(
        Panel.fit(
            "[bold cyan]Automated Outreach Pipeline[/bold cyan]\n"
            f"[dim]Ocean.io → Prospeo → Email Finder → {config.EMAIL_PROVIDER.title()}[/dim]",
            border_style="cyan",
        )
    )
def _stage_header(number: int, name: str, description: str) -> None:
    console.print(
        f"\n[bold white]Stage {number}/4[/bold white]  "
        f"[cyan]{name}[/cyan]  [dim]{description}[/dim]"
    )
def _companies_table(domains: List[str]) -> None:
    table = Table(box=box.SIMPLE, show_header=True, header_style="bold")
    table.add_column("#", style="dim", width=4)
    table.add_column("Domain")
    for i, d in enumerate(domains, 1):
        table.add_row(str(i), d)
    console.print(table)
def _contacts_table(contacts: List[Contact]) -> None:
    table = Table(box=box.SIMPLE, show_header=True, header_style="bold")
    table.add_column("#", style="dim", width=4)
    table.add_column("Name")
    table.add_column("Title")
    table.add_column("Company")
    table.add_column("LinkedIn", overflow="fold")
    for i, c in enumerate(contacts, 1):
        table.add_row(str(i), c.display_name, c.title, c.company_name or c.company_domain, c.linkedin_url)
    console.print(table)

def _email_table(contacts: List[Contact]) -> None:
    table = Table(box=box.SIMPLE, show_header=True, header_style="bold")
    table.add_column("#", style="dim", width=4)
    table.add_column("Name")
    table.add_column("Title")
    table.add_column("Company")
    table.add_column("Email")
    table.add_column("V", justify="center", width=3)
    for i, c in enumerate(contacts, 1):
        email_display = c.email or "[dim]—[/dim]"
        if c.email_verified:
            verified = "[green]✓[/green]"
        elif c.email:
            verified = "[yellow]~[/yellow]"
        else:
            verified = "[red]✗[/red]"
        table.add_row(str(i), c.display_name, c.title, c.company_name or c.company_domain, email_display, verified)
    console.print(table)

def _safety_checkpoint(contacts: List[Contact], dry_run: bool, auto_yes: bool) -> bool:
    sendable = sum(1 for c in contacts if c.email and "*" not in c.email)
    masked = sum(1 for c in contacts if c.email and "*" in c.email)
    skippable = sum(1 for c in contacts if not c.email)
    skip_parts = []
    if skippable:
        skip_parts.append(f"[yellow]{skippable} no email[/yellow]")
    if masked:
        skip_parts.append(f"[yellow]{masked} masked (Prospeo free tier)[/yellow]")
    skip_note = "  •  " + ", ".join(skip_parts) if skip_parts else ""
    dry_note = "\n[dim italic](dry-run — no emails will actually fire)[/dim italic]" if dry_run else ""
    console.print(
        Panel(
            f"[bold]Ready to send [green]{sendable}[/green] emails[/bold]{skip_note}{dry_note}",
            title="[bold yellow]Safety Checkpoint[/bold yellow]",
            border_style="yellow",
        )
    )
    _email_table(contacts)
    if dry_run:
        console.print("[dim]Dry-run mode — skipping send.[/dim]")
        return False
    if auto_yes:
        console.print("[dim]Auto-confirmed (--yes flag).[/dim]")
        return True
    answer = console.input("\n[bold]Proceed with sending? [y/N][/bold] ").strip().lower()
    return answer in ("y", "yes")

_FIELDNAMES = [
    "status", "first_name", "last_name", "title",
    "company_name", "company_domain", "email", "email_verified",
    "linkedin_url", "message_id", "error", "sent_at",
]

def _build_rows(results: List[SendResult]) -> List[dict]:
    rows = []
    for r in results:
        c = r.contact
        rows.append({
            "status": r.status,
            "first_name": c.first_name,
            "last_name": c.last_name,
            "title": c.title,
            "company_name": c.company_name,
            "company_domain": c.company_domain,
            "email": c.email or "",
            "email_verified": c.email_verified,
            "linkedin_url": c.linkedin_url,
            "message_id": r.message_id or "",
            "error": r.error or "",
            "sent_at": r.timestamp.isoformat(),
        })
    return rows

def _save_csv(results: List[SendResult], seed_domain: str, timestamp: str) -> str:
    os.makedirs("output", exist_ok=True)
    path = f"output/{seed_domain.replace('.', '_')}_{timestamp}.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=_FIELDNAMES)
        writer.writeheader()
        writer.writerows(_build_rows(results))
    return path

def _save_excel(results: List[SendResult], seed_domain: str, timestamp: str) -> str:
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter
    os.makedirs("output", exist_ok=True)
    path = f"output/{seed_domain.replace('.', '_')}_{timestamp}.xlsx"
    rows = _build_rows(results)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Outreach"
    header_fill = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    for col_idx, name in enumerate(_FIELDNAMES, 1):
        cell = ws.cell(row=1, column=col_idx, value=name)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")
    linkedin_col = _FIELDNAMES.index("linkedin_url") + 1
    status_col   = _FIELDNAMES.index("status") + 1
    for row_idx, row in enumerate(rows, 2):
        for col_idx, key in enumerate(_FIELDNAMES, 1):
            value = row[key]
            cell = ws.cell(row=row_idx, column=col_idx, value=str(value))

            if col_idx == linkedin_col and str(value).startswith("http"):
                cell.hyperlink = str(value)
                cell.font = Font(color="0563C1", underline="single")

            if col_idx == status_col:
                color = {"sent": "C6EFCE", "failed": "FFC7CE", "skipped": "FFEB9C"}.get(str(value), "FFFFFF")
                cell.fill = PatternFill(start_color=color, end_color=color, fill_type="solid")
    for col_idx in range(1, len(_FIELDNAMES) + 1):
        max_len = max(
            len(str(ws.cell(r, col_idx).value or ""))
            for r in range(1, len(rows) + 2)
        )
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max_len + 2, 45)
    ws.freeze_panes = "A2"
    wb.save(path)
    return path
def _cache_path(seed_domain: str) -> str:
    os.makedirs("output", exist_ok=True)
    return f"output/.contacts_cache_{seed_domain.replace('.', '_')}.json"
def _save_contacts_cache(contacts: List[Contact], seed_domain: str) -> None:
    path = _cache_path(seed_domain)
    data = [c.__dict__ for c in contacts]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
def _load_contacts_cache(seed_domain: str) -> List[Contact]:
    from stages.prospeo import _clean_linkedin_url
    path = _cache_path(seed_domain)
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    contacts = [Contact(**d) for d in data]
    for c in contacts:
        c.linkedin_url = _clean_linkedin_url(c.linkedin_url)
    return contacts
def _summary(results: List[SendResult], csv_path: str, xlsx_path: str) -> None:
    sent = sum(1 for r in results if r.status == "sent")
    failed = sum(1 for r in results if r.status == "failed")
    dry_run = sum(1 for r in results if r.error == "dry-run")
    masked = sum(1 for r in results if r.error and "masked" in r.error)
    other_skipped = sum(1 for r in results if r.status == "skipped" and r.error not in ("dry-run",) and not (r.error and "masked" in r.error))
    lines = [f"[green]✓  Sent:    {sent}[/green]"]
    if dry_run:
        lines.append(f"[dim]~  Dry-run: {dry_run}[/dim]  (no emails fired)")
    if masked:
        lines.append(f"[yellow]~  Masked:  {masked}[/yellow]  (Prospeo free tier — upgrade for full emails)")
    if other_skipped:
        lines.append(f"[yellow]~  Skipped: {other_skipped}[/yellow]  (no email resolved)")
    lines.append(f"[red]✗  Failed:  {failed}[/red]")
    lines.append(f"\n[dim]CSV  → {csv_path}[/dim]")
    lines.append(f"[dim]Excel → {xlsx_path}[/dim]")
    console.print(Panel("\n".join(lines), title="[bold green]Pipeline Complete[/bold green]", border_style="green"))

def run(seed_domain: str, dry_run: bool, auto_yes: bool) -> None:
    _banner()
    console.print(f"\nSeed domain: [bold]{seed_domain}[/bold]")

    # ── Stage 1: Ocean.io ────────────────────────────────────────────────────
    _stage_header(1, "Ocean.io", "Finding lookalike companies…")
    with Progress(SpinnerColumn(), TextColumn("{task.description}"), transient=True) as p:
        t = p.add_task("Querying Ocean.io…")
        companies = find_lookalikes(seed_domain)
        p.update(t, completed=True)
    if not companies:
        console.print("[red]No lookalike companies found. Check OCEAN_API_KEY and quota.[/red]")
        sys.exit(1)
    console.print(f"  [green]✓[/green] {len(companies)} companies found")
    _companies_table([c.domain for c in companies])

    # ── Stage 2: Prospeo ─────────────────────────────────────────────────────
    _stage_header(2, "Prospeo", "Finding decision-makers…")
    contacts: List[Contact] = []
    with Progress(SpinnerColumn(), TextColumn("{task.description}"), BarColumn(), TaskProgressColumn(), transient=True) as p:
        t = p.add_task("Querying Prospeo…", total=len(companies))
        for company in companies:
            contacts.extend(find_decision_makers([company]))
            p.advance(t)
    if not contacts:
        cached = _load_contacts_cache(seed_domain)
        if cached:
            console.print(f"  [yellow]![/yellow] Prospeo quota exhausted — loaded {len(cached)} contacts from cache")
            contacts = cached
        else:
            console.print("[red]No contacts found. Check PROSPEO_API_KEY and quota.[/red]")
            sys.exit(1)
    else:
        _save_contacts_cache(contacts, seed_domain)
    console.print(f"  [green]✓[/green] {len(contacts)} decision-makers found")
    _contacts_table(contacts)

    # ── Stage 3: Email Resolution (Prospeo linkedin-email-finder) ───────────
    _stage_header(3, "Email Finder", "Resolving work emails via Prospeo…")
    with Progress(SpinnerColumn(), TextColumn("{task.description}"), transient=True) as p:
        p.add_task("Resolving emails…")
        contacts = resolve_emails(contacts)
    resolved_count = sum(1 for c in contacts if c.email)
    console.print(f"  [green]✓[/green] {resolved_count} / {len(contacts)} emails resolved")

    # ── Safety checkpoint ────────────────────────────────────────────────────
    confirmed = _safety_checkpoint(contacts, dry_run=dry_run, auto_yes=auto_yes)

    # ── Stage 4: Brevo ───────────────────────────────────────────────────────
    _stage_header(4, config.EMAIL_PROVIDER.title(), "Sending outreach emails…")
    if confirmed:
        sendable = [c for c in contacts if c.email]
        results: List[SendResult] = []
        no_email = [SendResult(contact=c, status="skipped", error="no email resolved") for c in contacts if not c.email]

        with Progress(SpinnerColumn(), TextColumn("{task.description}"), BarColumn(), TaskProgressColumn(), transient=True) as p:
            t = p.add_task("Sending…", total=len(sendable))
            for contact in sendable:
                results.extend(send_outreach([contact]))
                p.advance(t)
        results.extend(no_email)
    else:
        reason = "dry-run" if dry_run else "user cancelled"
        results = [SendResult(contact=c, status="skipped", error=reason) for c in contacts]
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    csv_path = _save_csv(results, seed_domain, timestamp)
    xlsx_path = _save_excel(results, seed_domain, timestamp)
    _summary(results, csv_path, xlsx_path)

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Automated cold-outreach pipeline: one domain in, emails out.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("seed_domain", help="Seed company domain (e.g. stripe.com)")
    parser.add_argument("--dry-run", action="store_true", help="Run all stages but skip sending")
    parser.add_argument("--yes", "-y", action="store_true", help="Skip safety checkpoint")
    parser.add_argument("--verbose", "-v", action="store_true", help="Debug logging")
    args = parser.parse_args()
    setup_logging(verbose=args.verbose)
    config.validate()
    seed = args.seed_domain.lower().removeprefix("www.").strip("/")
    run(seed_domain=seed, dry_run=args.dry_run, auto_yes=args.yes)

if __name__ == "__main__":
    main()
