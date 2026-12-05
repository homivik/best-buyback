# Best Buyback · Bengaluru

Describe your old phone by voice or text. The app checks 9 buyback sites (Cashify, Cashkr, InstaCash, Ovantica, Mobilegoo, RecycleDevice, XtraCover, Budli, Sahivalue), then tells you where you'll get the most.

## Run it (Mac)

```bash
cd bestbuyback
./run.sh            # first run creates .venv and installs 4 packages
```

Open **http://localhost:8790** in Chrome, tap the mic and speak, for example:
"iPhone 13, 128 GB, about a year old, light scratches on the back, battery 86%, I have the box and bill".
Check the details, then press **Compare 9 sites**. Each site's result appears as it comes in; a full comparison takes about 20–40 seconds. Repeats are cached for 12 hours.

It drives your installed Google Chrome in the background (headless). If you don't have Chrome, run
`.venv/bin/python -m playwright install chromium` once.

Command line, without the UI:
```bash
.venv/bin/python -m app.cli "Samsung Galaxy S23 256GB, 8 months old, minor scratches, no box"
```

Optional: `export ANTHROPIC_API_KEY=...` before `./run.sh` to have Claude parse the voice description (better on messy speech). Without it, a built-in rule parser is used.

## What each site gives you

| Site | Number | Why |
|---|---|---|
| Sahivalue | **Exact quote** for your condition | Public form prices live, no login. Only fully working phones; Mumbai-based (confirm Bengaluru pickup) |
| Cashify | "Up to" price per storage variant → estimate | Exact quote needs phone-number OTP login |
| Cashkr | "Up to" price per storage variant → estimate | Condition-based figure is hidden until login |
| InstaCash | "Get up to" price per variant → estimate | Final offer comes from their in-app diagnostic |
| Ovantica | "Regular price" per variant → estimate | Bengaluru-based; exact value after questionnaire + login |
| Mobilegoo | Base price per variant → estimate | Calculator asks for a phone number before the final figure |
| RecycleDevice | "Sell & get up to" per variant → estimate | Exact price after their condition questions |
| XtraCover | "Get up to" per variant → estimate | Exact value needs questionnaire + sign-in; smaller model list |
| Budli | "Up to" price per model → estimate | Quote form is behind reCAPTCHA |

Estimates = public top price × condition multipliers in `app/pricing.py` (grade, age, screen, faults, battery, box/bill).
"In hand" = estimate × a per-site reliability factor (`RELIABILITY`), reflecting how often quotes drop at pickup.
Both are judgement calls you can tune.

## Ground rules baked in

- The app never logs in, never fills in your phone number, and never presses Sahivalue's **Submit** (which would send a real sell request). It only reads prices.
- It doesn't try to get around CAPTCHAs or bot blocks; if a site blocks it, that site shows "no quote" with the reason.
- One visit per site per lookup (at most 5 sites at once), cached for 12 hours.

## Deploying (Render)

The price checker drives a real browser, so it needs a host that can run Chromium. Vercel and other serverless hosts can't. The repo ships a `Dockerfile` (Microsoft's Playwright image) and a `render.yaml` blueprint:

1. On render.com: **New → Blueprint**, connect this GitHub repo, apply.
2. Leave `BBB_SITE_URL` empty until you have a domain; the app uses the address it's opened at.
3. Tuning (set in `render.yaml`): `BBB_PARALLEL` browser tabs at once (default 5; 2 on Render's free plan), `BBB_PAGE_TIMEOUT_MS` per page step (default 20000) and `BBB_SITE_TIMEOUT` seconds per site (default 60). Images, fonts and video are skipped while reading prices (`BBB_LIGHT=0` turns that off).

## Search engines

Set `BBB_SITE_URL` to the public address (e.g. `BBB_SITE_URL=https://yourdomain.in ./run.sh`) so canonical, Open Graph, sitemap and robots URLs are absolute. Without it they're built from the request host.

Crawler-facing routes: `/robots.txt` (search engines and AI assistants allowed, `/api/` disallowed), `/sitemap.xml`, `/llms.txt` (plain summary for AI assistants), `/site.webmanifest`, `/og.png`. The page carries JSON-LD (WebSite, WebApplication with Bengaluru `areaServed`, HowTo, FAQPage) and a visible FAQ that matches it. API responses send `X-Robots-Tag: noindex`.

## Files

```
app/condition.py   voice text → structured condition (rules, or Claude if API key set)
app/matching.py    model-name matching across sites' naming styles
app/pricing.py     estimates, reliability, ranking, recommendation text
app/fetchers/      one file per site
app/server.py      FastAPI: /api/parse, /api/compare, /api/compare/stream (NDJSON), serves static/index.html, robots/sitemap/llms.txt
static/index.html  the UI: describe → check details → live comparison
```

Phones only for now. Laptops and tablets need their own category pages per site.
