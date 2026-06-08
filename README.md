# Automated Cold-Outreach Pipeline

A fully automated 4-stage cold-outreach pipeline. One domain in — lookalike companies found, decision-makers sourced, emails resolved, outreach sent. Zero manual steps.

```
python pipeline.py stripe.com
```

---

## How It Works

```
Input: stripe.com
    ↓
Stage 1 · Ocean.io      → finds 10 companies similar to stripe.com
    ↓
Stage 2 · Prospeo       → finds C-suite / VP contacts + LinkedIn URLs
    ↓
Stage 3 · Email Finder  → resolves verified work emails for each contact
    ↓
Safety Checkpoint       → shows summary table, asks y/N before sending
    ↓
Stage 4 · Brevo/Resend  → sends personalized outreach email to each contact
    ↓
Output: results saved as CSV + Excel
```

---

## Project Structure

```
pipeline.py              ← entry point, orchestrates all 4 stages
config.py                ← loads .env, validates required keys
models.py                ← Company, Contact, SendResult dataclasses

stages/
  ocean.py               ← Stage 1: Ocean.io lookalike discovery
  prospeo.py             ← Stage 2: Prospeo decision-maker search
  eazyreach.py           ← Stage 3: email resolution via Prospeo
  brevo.py               ← Stage 4: Brevo email sender
  resend_email.py        ← Stage 4: Resend email sender (alternative)

utils/
  http.py                ← rate limiter, retry logic, API error handling
  logger.py              ← Rich logging setup

output/                  ← CSV + Excel results saved here
.env.example             ← template for environment variables
```

---

## Setup

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
```

Edit `.env` and fill in your API keys:

```env
OCEAN_API_KEY=your_ocean_api_key
PROSPEO_API_KEY=your_prospeo_api_key
EAZYREACH_CLIENT_ID=your_eazyreach_client_id
EAZYREACH_CLIENT_SECRET=your_eazyreach_client_secret
EMAIL_PROVIDER=brevo                        # or resend
BREVO_API_KEY=your_brevo_api_key
RESEND_API_KEY=your_resend_api_key
SENDER_EMAIL=you@yourdomain.com
SENDER_NAME=Your Name
```

### 3. API Accounts Required

| Service | Purpose | Sign Up |
|---------|---------|---------|
| Ocean.io | Lookalike company discovery | ocean.io |
| Prospeo | Decision-maker search + emails | prospeo.io |
| Brevo | Transactional email sending | brevo.com |
| Resend *(optional)* | Alternative email sender | resend.com |

---

## Usage

```bash
# Full run — finds companies, contacts, emails, sends outreach
python pipeline.py stripe.com

# Dry run — all stages but no emails sent
python pipeline.py stripe.com --dry-run

# Skip confirmation prompt
python pipeline.py stripe.com --yes

# Verbose logging
python pipeline.py stripe.com --verbose
```

Any company domain works as input:

```bash
python pipeline.py shopify.com
python pipeline.py razorpay.com
python pipeline.py zomato.com
```

---

## Output

Every run saves two files in `output/`:

| File | Contents |
|------|---------|
| `domain_TIMESTAMP.csv` | Raw data, all contacts and send status |
| `domain_TIMESTAMP.xlsx` | Styled Excel — blue header, colour-coded status, clickable LinkedIn links |

### Status values in output

| Status | Meaning |
|--------|---------|
| `sent` | Email delivered successfully |
| `skipped` | No valid email found |
| `failed` | Brevo/Resend returned an error |

---

## Features

- **Rate limit handling** — respects API limits, skips on 429 without crashing
- **Cache fallback** — if Prospeo quota is exhausted, loads contacts from last successful run
- **LinkedIn URL sanitisation** — percent-encodes special characters (emoji etc.)
- **Safety checkpoint** — shows full contact + email table before any email fires
- **Dual email provider** — switch between Brevo and Resend via `EMAIL_PROVIDER` in `.env`
- **Modular stages** — each stage is one file, easy to swap or extend

---

## Switching Email Provider

In `.env`:

```env
EMAIL_PROVIDER=brevo    # use Brevo
EMAIL_PROVIDER=resend   # use Resend
```

No code changes needed.

---

## Author

Ashutosh Yadav · ashutosh@ashutosh.engineer
