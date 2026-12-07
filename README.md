# LeadFlow: Lead Sourcing and Human-in-the-Loop Outreach for a Web Agency

[![tests](https://github.com/Sasmitha000/Leadflow-outreach-engine/actions/workflows/tests.yml/badge.svg)](https://github.com/Sasmitha000/Leadflow-outreach-engine/actions/workflows/tests.yml)

LeadFlow finds local businesses that could use a better website or booking funnel, audits their
online presence, drafts a tailored first message for each one, and helps one person send those
messages quickly from a laptop or phone. It then **learns from the replies** which message, niche,
country and send time work best, and reorders the next day's queue around that.

Built for my agency, DEGITALDEVS. **Status:** in early real use (first outreach session: about 15
messages), so the optimizer is still in its learning phase. Runs locally; nothing is hosted.

## Why it is built this way
- **A person sends every message.** LeadFlow opens the right chat (Instagram `ig.me`, Messenger `m.me`,
  WhatsApp `wa.me`, LinkedIn) and copies the drafted text; you review it and press send. No bots log into
  accounts and nothing is sent automatically, which keeps it inside the platforms' rules on automation.
- **Every lead says where it came from** (`Source: OpenStreetMap node/…`, `Source: Meta Ad Library API, ad …`).
  Contact details are only filled in when the source lists them: no guessed Instagram handles or numbers.
- **The optimizer refuses to over-read small numbers** (details below).

## Features
| Module | What it does |
|---|---|
| **Finder** | Searches OpenStreetMap for businesses of a type in a city (`jewellery in Kandy`, `dentist`), via Nominatim + Overpass, with three fallback servers and clear "why nothing was found" messages. Independent businesses with a public Instagram, phone or website rank first; duplicates are skipped. For EU/UK markets it can also use Meta's Ad Library API. |
| **Auditor** | Visits each lead's website and detects Linktree / bio-link pages, WhatsApp-only funnels, broken sites and the CMS in use. |
| **Message engine** | Template library with `{{business_name}}`, `{{city}}`, `{{detected_issue}}` and more; a rules-based "smart" message chosen from the audit result; optional Gemini rewrite of the opening line. |
| **Dispatcher** | Keyboard-driven queue: open the chat and copy the message, then mark sent / skipped / follow-up / replied. Shows each lead's local time; follow-ups are due 48 hours after the first message. |
| **Optimizer** | Learns from your sends and replies (see below), reorders the queue and pre-selects the template for each lead, with the reason shown. |
| **Telegram companion** | Sends lead cards to your phone; tapping **Sent** in Telegram updates the database. |
| **Analytics** | Pipeline, reply/call/close rates, revenue, niche and country tables, and "What works". |

## How the optimizer decides (`app/services/optimizer.py`)
- Each lead you mark **sent** is one trial; it counts as a reply if it later reaches replied, call booked,
  proposal sent or won.
- It groups trials by **message template, niche, country, channel, and send time in the lead's own time
  zone** (morning, midday, afternoon, evening, off-hours).
- Rates are smoothed towards the overall reply rate (a Beta prior worth 5 sends), and nothing is called
  "best" before **10 sends**. One reply out of two sends does not make a winner.
- **Queue order:** leads in better-replying niches and countries, and leads currently in their best local
  time slot, move up (follow-ups due always come first).
- **Template choice:** Thompson sampling, which mostly uses the current winner but keeps testing the others. Until 20
  tracked sends exist, it uses your default template.

## Quick start (macOS)
```bash
python3 -m venv venv
./venv/bin/pip install -r requirements.txt pytest
./venv/bin/python -m pytest tests        # offline tests, no network or keys needed
./venv/bin/python seed_leads.py          # optional: load FICTIONAL demo leads
./run.sh                                 # http://localhost:8000  (LEADFLOW_PORT=8010 ./run.sh for another port)
```
Telegram (bot token from @BotFather, chat id) and an optional Gemini API key are entered on the
**Settings** page and stored in the local database, never in the code.

## Data, privacy and limits
- `data/leads.db` holds your leads, outreach history and API keys. It is git-ignored; never commit it.
- Lead sources are public business listings (OpenStreetMap, Meta's Ad Library). Message businesses, not
  private individuals, keep each message relevant to the business, and stop when someone asks you to.
- Meta's Ad Library API only returns commercial ads delivered in the EU/UK (plus political and issue ads),
  so ad-based sourcing for Sri Lanka, the UAE, the US and similar markets is done by searching the
  Ad Library website and pasting results into the importer.
- OpenStreetMap coverage varies by city; many listings have no Instagram or phone, so use the Google Maps
  link on the lead to find contact details.
- Early-stage: one person's usage, small numbers; the optimizer's suggestions mean little until there are
  dozens of sends per group.

## Tests
`tests/` covers lead sourcing (business-type mapping, server fallback, error pages, no guessed contact
details, duplicate skipping) and the optimizer (time-zone conversion, small-sample handling, template
choice, queue boost, dashboard pages).

## How this was built (AI-use disclosure)
The original version was written with an AI coding assistant (Claude) from my specification; it
had issues, so I reviewed it, fixed problems and wrote some parts by hand. The later rework (real-source lead finding replacing a hardcoded list, the optimizer, the tests and this
README) was written with an AI coding assistant (Claude) from my requirements; I tested each change on
my own data and machine.
