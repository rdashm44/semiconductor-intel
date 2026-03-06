# Semiconductor Intel Daily Digest

An AI-powered agent that monitors the semiconductor value chain daily,
aggregates earnings reports, news, partnerships, and filings, then emails a
topic-organized digest to subscribers.

**Stack:** GitHub Actions (scheduler) · Claude API (summarization) · SendGrid (email delivery) · NewsAPI · SEC EDGAR · GitHub Pages (signup form)

---

## Tracked Companies

| Segment | Companies |
|---|---|
| Chip Designers (Fabless) | NVIDIA, AMD, Qualcomm, Broadcom, Marvell |
| Foundries / IDMs | TSMC, Samsung, Intel, GlobalFoundries |
| Equipment & Materials | ASML, Applied Materials, Lam Research, KLA, ASM International |
| EDA / IP / Memory | Synopsys, Cadence, Arm, Micron, SK Hynix |

---

## Quick Start

### 1. Clone and install

```bash
git clone https://github.com/YOUR_USERNAME/semiconductor-intel.git
cd semiconductor-intel
pip install -r requirements.txt
```

### 2. Set environment variables

```bash
export ANTHROPIC_API_KEY="sk-ant-..."
export SENDGRID_API_KEY="SG...."
export NEWS_API_KEY="..."
export ALPHA_VANTAGE_API_KEY="..."       # optional
export DIGEST_FROM_EMAIL="digest@yourdomain.com"
export UNSUBSCRIBE_URL="https://your-unsubscribe-url.com"
```

### 3. Test locally

```bash
# Dry run — collect + process, print JSON, no email
python main.py --dry-run

# Generate HTML preview file
python main.py --preview
open digest_preview.html

# Send to a single test address
python main.py --send-test your@email.com
```

---

## GitHub Setup

### Required Secrets

Go to **Settings → Secrets and variables → Actions** and add:

| Secret | Description |
|---|---|
| `ANTHROPIC_API_KEY` | Anthropic API key |
| `SENDGRID_API_KEY` | SendGrid API key |
| `NEWS_API_KEY` | NewsAPI key (newsapi.org) |
| `DIGEST_FROM_EMAIL` | Verified sender email in SendGrid |
| `ALPHA_VANTAGE_API_KEY` | Alpha Vantage key (optional) |
| `UNSUBSCRIBE_URL` | URL for unsubscribe link in emails |

### Enable GitHub Pages (signup form)

1. Go to **Settings → Pages**
2. Source: `Deploy from a branch`
3. Branch: `main`, folder: `/web`
4. Your signup form will be at `https://YOUR_USERNAME.github.io/semiconductor-intel/`

### Formspree (signup form backend)

1. Sign up at [formspree.io](https://formspree.io)
2. Create a new form
3. Replace `YOUR_FORM_ID` in `web/index.html` with your form ID

### Trigger manually

Go to **Actions → Semiconductor Intel Daily Digest → Run workflow**

Choose from:
- `production` — full run with email delivery
- `dry-run` — collect + process, log JSON output
- `preview` — render HTML, download as artifact

---

## Managing Subscribers

Edit `subscribers/subscribers.csv` directly:

```csv
email,name,subscribed_at
alice@example.com,Alice Smith,2026-03-06
bob@example.com,Bob Jones,2026-03-07
```

---

## Adding a Company

Add a new entry to `config/companies.yaml`:

```yaml
- name: Your Company
  ticker: TICK
  segment: fabless          # fabless | foundry | idm | equipment | eda | ip | memory
  cik: "0001234567"         # SEC CIK (null if not US-listed)
  ir_url: https://investors.yourcompany.com/news-releases
  search_terms:
    - Your Company
    - TICK
  ir_selectors:
    list: "div.news-release"
    title: "a"
    date: "span.date"
```

No code changes needed.

---

## Architecture

```
GitHub Actions (cron: Mon–Fri 7am ET)
        │
        ▼
  Data Collection
  ├── NewsAPI          → articles (last 24h)
  ├── SEC EDGAR API    → 8-K, 10-Q, 10-K filings
  ├── IR page scraper  → press releases
  └── Earnings API     → EPS results vs estimates
        │
        ▼
  Claude API (claude-sonnet-4-6)
  └── Deduplicate → Categorize → Summarize → Flag high importance
        │
        ▼
  Email (Jinja2 + SendGrid)
  └── Topic-organized HTML digest → subscribers
```

---

## Free Tier Limits

| Service | Free Tier |
|---|---|
| GitHub Actions | 2,000 min/month |
| SendGrid | 100 emails/day |
| NewsAPI | 100 req/day |
| SEC EDGAR | Unlimited |
| Alpha Vantage | 25 req/day |
| Formspree | 50 submissions/month |
| Anthropic Claude | Pay-per-use (~$0.05–0.15/day) |
