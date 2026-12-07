# Lead Generation & High-Speed Multi-Channel Outreach System
## Complete System Specification, Strategy & Implementation Blueprint

---

### 1. Executive Summary & Core Objectives

- **Target Output**: Enable sending 50 high-converting, personalized direct messages in **under 45 minutes** every morning.
- **Agency Service**: Custom web development, mobile booking funnels, and eCommerce store creation.
- **Core Market Inefficiency**: Businesses spending \$500 – \$10,000+/month on Meta and Google Ads, but directing paid traffic to unbranded Linktrees, dead WhatsApp chats, or broken/slow mobile pages.
- **Safety Standard**: **Human-in-the-loop, no automation**. Uses human-in-the-loop rapid dispatch (1-click clipboard copy + direct app deep-linking) to respect all Instagram, Facebook, and WhatsApp anti-automation rules.
- **Mobile Freedom**: Integrated **Telegram Companion Bot** allowing complete morning outreach execution from a smartphone anywhere without opening a laptop.
- **Omnichannel Capability**: Instagram DM, Facebook Page Messenger (`m.me`), WhatsApp Direct (`wa.me`), Google Maps, and LinkedIn.

---

### 2. High-Converting Niche Prioritization Matrix

| Priority Tier | Niche | Primary Markets | Deal Value ($ USD) | Core Web Pitch |
| :--- | :--- | :--- | :--- | :--- |
| **Tier 1 (Highest ROI)** | **MedSpas, Aesthetic Clinics, Cosmetic Dentists** | US, UK, Australia, UAE | \$1,500 – \$5,000+ | Running Meta ads for \$500–\$3,000 treatments straight to Linktree or slow pages. Need sleek, high-trust booking funnels. |
| **Tier 1 (High Ticket)** | **High-Ticket Home Services** (Roofing, HVAC, Solar, Luxury Remodeling) | US, UK, Canada, Australia | \$2,000 – \$6,000+ | High ad spend on Google & Meta with no instant mobile quote calculator or emergency lead capture mechanism. |
| **Tier 2 (High Need)** | **High-End Retail & Boutiques** (Jewelry, Fashion, Luxury Goods) | Global & Sri Lanka | \$800 – \$2,500+ | Running Instagram ads with "DM to order" or messy WhatsApp catalogs. Need Shopify/custom fast checkout. |
| **Tier 2 (Recurring)** | **Boutique Fitness Studios & High-Ticket Coaches** | Global | \$1,000 – \$3,000 | Ads running to generic link pages without automated class scheduling, client transformation showcases, or direct payment checkout. |
| **Tier 3 (Local Priority)** | **Sri Lanka Tourism, Luxury Villas & Exporters** | Sri Lanka / Regional | \$500 – \$1,800 | High OTA commission reliance (Booking.com/Airbnb) or DM-based booking. Need direct card-booking engine. |

---

### 3. Lead Discovery & Instant Audit Engine

The system sources and pre-qualifies leads using four integrated methods:

1. **Meta Ad Library Query Engine**:
   - Searches active ads by country (`US`, `GB`, `AU`, `CA`, `LK`) and niche keyword.
   - Extracts business name, Instagram handle, Facebook page ID, and ad destination URL.
2. **Secondary Instagram Account Search**:
   - Allows safe querying of niche hashtags, competitor followers, and local geotags without risking the main outreach profile.
3. **Google Maps (Google Business Profile) Search & Parser**:
   - Identifies local businesses running ads or ranking with high review counts but missing website URLs or linking to inactive Facebook pages.
4. **Bulk CSV / URL Rapid Importer**:
   - Paste a list of URLs, Instagram handles, or upload spreadsheets for batch automated auditing.

#### Automated Website & Ad Audit Pipeline
For every lead discovered or imported, the auditor automatically inspects:
- **Presence**: Does a website link exist in the ad or bio?
- **Bridge Link Detection**: Is the link a Linktree, Beacons, Bio.site, WhatsApp chat, or Google Form? (Flags prime ad-waste lead).
- **Technical Health**: HTTP status code, SSL certificate validity, mobile viewport presence.
- **Platform/CMS**: Detects WordPress, Shopify, Wix, Squarespace, Webflow, or None.
- **Sales Angle Tagging**: Automatically assigns the ideal outreach pitch angle (`Wasted_Ad_Linktree`, `No_Website_DM_Orders`, `Slow_Mobile_Layout`, `Retail_Storefront_Needed`).

---

### 4. Timezone Intelligence Engine

Prevents outreach during inappropriate hours (e.g., 3:00 AM prospect local time) by mapping locations to IANA timezones and cross-referencing with Sri Lanka Standard Time (IST, UTC+5:30):

```
Prospect Local Time Window:
  00:00 – 08:59  ==>  🔴 SLEEPING        (Outreach Blocked / Flagged)
  09:00 – 17:30  ==>  🟢 ACTIVE HOURS     (Optimal Sending Window)
  17:31 – 21:00  ==>  🟡 EVENING HOURS    (Acceptable for Retail / DMs)
  21:01 – 23:59  ==>  🔴 LATE NIGHT       (Do Not Message)
```

#### Sri Lanka Operating Schedule for Global Outreach:
- **Australia / New Zealand**: Best window from SL: **5:30 AM – 11:30 AM SLT**.
- **United Kingdom & Western Europe**: Best window from SL: **1:30 PM – 8:30 PM SLT**.
- **United States & Canada (EST/CST)**: Best window from SL: **6:30 PM – 11:30 PM SLT**.
- **Sri Lanka & Local Businesses**: Best window: **9:00 AM – 5:00 PM SLT**.

The dashboard sorts daily lead batches by **"Best Time to Contact Right Now"**.

---

### 5. Triple-Tier Scripting Engine & A/B Analytics

#### Tier 1: Smart Modular Script Engine (Instant & Automatic)
Dynamically constructs an outreach message using 4 audited components:
$$\text{Personalized Hook} + \text{Audited Pain Point} + \text{Commercial Consequence} + \text{Low-Friction CTA}$$

*Example (Ad to Linktree)*:
> *"Hey {{business_name}} team! Saw your active Instagram ad for {{ad_service}}. The creative looks great, but noticed the ad links to a Linktree instead of a dedicated mobile booking funnel. You're likely losing 30–40% of the paid clicks you're already funding. Put together a quick 30s video showing how a direct booking page would look for your offer—mind if I send it over?"*

#### Tier 2: Custom Script Library
- Allows adding your own custom scripts with placeholder tags:
  `{{business_name}}`, `{{city}}`, `{{country}}`, `{{ad_service}}`, `{{detected_issue}}`.
- Save multiple variations: *MedSpa Hook*, *Home Improvement Quote Hook*, *Retail Storefront Hook*, *Follow-up Day 2*, *Follow-up Day 5*.
- Quick tab selector switches scripts in 1 click.

#### Tier 3: 1-Click AI Customizer (For High-Value Leads)
- Uses an AI API (Gemini or OpenAI) to analyze the lead's bio, recent ad text, and services.
- Generates a bespoke, punchy 2-sentence opening hook in under 2 seconds.

#### Script Performance & A/B Tracking
- Every outbound message logs the script variation used (`Script_A`, `Script_B`, `Custom_1`, `AI_Hook`).
- Tracks **Sent $\rightarrow$ Replied $\rightarrow$ Call Booked $\rightarrow$ Closed Won**.
- Renders an A/B analytics table showing exact **Reply Rate %** and **Closed Dollar Volume** per script so you can scale winning messages.

---

### 6. Omnichannel Dispatch Workflow

The system equips every lead card with instant 1-click launchers across 5 platforms:

1. **Instagram DM**: Deep-links to `https://ig.me/m/{username}` (launches desktop browser or mobile app).
2. **Facebook Page Messenger**: Deep-links to `https://m.me/{fb_page_id_or_username}`.
3. **WhatsApp Direct**: Deep-links to `https://wa.me/{phone}?text={encoded_script}`.
4. **Google Maps (GBP)**: Direct link to view customer reviews, street address, and phone number.
5. **LinkedIn**: Direct link to company or founder profile.

**Fallback Rule**: If Instagram DMs are closed or restricted to followers, 1-click shifts outreach to Facebook Messenger or WhatsApp without losing momentum.

---

### 7. Mobile Telegram Companion Bot

Enables executing the 50 morning DMs from a smartphone while commuting or away from the desk:

1. **Push Batch**: In the dashboard, click **"📲 Push Today's Batch to Telegram"** (or auto-push at 8:00 AM).
2. **Interactive Lead Card**: Telegram displays business details, local time, and the personalized script in a code block.
3. **1-Tap Clipboard Copy**: Tapping the code block on iOS/Android copies the entire message to your clipboard.
4. **1-Tap IG App Launch**: Tapping `[ 🚀 Open Instagram DM ]` opens the official Instagram mobile app directly into the DM conversation.
5. **Status Sync**: Tapping `[ ✅ Sent ]`, `[ ⏭ Skip ]`, or `[ 🔄 Follow-up ]` in Telegram instantly updates the local SQLite database and sends the next lead card.

---

### 8. Local System Architecture & Tech Stack

```
lead_gen/
├── app/
│   ├── main.py                  # FastAPI application entry point
│   ├── database.py              # SQLite connection & schema models
│   ├── timezone_engine.py       # Live timezone & golden-hour calculator
│   ├── auditor.py               # Website & ad destination crawler
│   ├── scrapers/
│   │   ├── meta_ad_library.py   # Meta Ad Library query connector
│   │   ├── ig_search.py         # Secondary IG search helper
│   │   └── gmaps_parser.py      # Google Maps data parser
│   ├── script_engine.py         # Modular templates, custom library & AI hook
│   ├── telegram_bot.py          # Interactive Telegram companion service
│   └── routers/
│       ├── leads.py             # CRUD & dispatch API
│       ├── scripts.py           # Script library & performance tracking
│       ├── importer.py          # CSV & bulk URL entry
│       └── analytics.py         # Funnel & revenue metrics
├── static/
│   ├── css/                     # Tailwind styling
│   └── js/                      # Speed-dial hotkeys, clipboard & Chart.js
├── templates/
│   ├── index.html               # Main Dashboard & Power DM Dispatcher
│   ├── leads.html               # Lead management & CSV importer
│   ├── scripts.html             # Script library & A/B performance
│   └── analytics.html           # Full deal closing analytics
├── data/
│   └── leads.db                 # Persistent local SQLite database
├── config.json                  # Telegram token, AI key, preferences
├── requirements.txt             # Python dependencies
└── run.sh                       # 1-click launch script
```

---

### 9. Development & Rollout Plan

- **Phase 1: Database & Core Backend**
  - Initialize SQLite database with complete lead, script, and analytics schema.
  - Implement Timezone Engine and Website Auditor.
- **Phase 2: Scripting & Analytics Engine**
  - Implement the 3 script tiers (Modular, Custom Library, AI customizer).
  - Implement A/B script tracking and conversion analytics.
- **Phase 3: Local Web Dashboard ("Power DM Dispatcher")**
  - Build UI with hotkeys (`Enter` to launch & copy, `1` for Sent, `2` for Skip, `3` for Follow-up).
  - Multi-channel quick launchers (Instagram, Facebook, WhatsApp, Maps, LinkedIn).
- **Phase 4: Sourcing Connectors & Telegram Bot**
  - Build Meta Ad Library scraper / manual bulk importer.
  - Configure the Telegram Bot with inline buttons and tap-to-copy mobile workflow.
- **Phase 5: Verification & Launch**
  - Test lead import, website audit, time calculation, clipboard dispatch, and Telegram sync.
