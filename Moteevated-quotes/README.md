# Moteevated Quote Intake & Lead Management System

A real backend replacement for the mailto-based quote form — Flask + SQLite + email.

## Run it locally

```
pip install flask requests
python app.py
```

Open:
- http://127.0.0.1:5000           — customer-facing quote form
- http://127.0.0.1:5000/dashboard — internal lead dashboard

`quotes.db` is created automatically. Until you set up email (below), every
"sent" email is written to `emails_log.txt` instead — so it's fully testable
with zero setup.

## Turn on real email (~10 minutes)

1. Sign up free at resend.com and verify a sending domain (or use their test domain to start).
2. Get an API key from their dashboard.
3. Set environment variables before running the app:

```
export RESEND_API_KEY=your_key_here
export FROM_EMAIL=quotes@yourdomain.com
export ADMIN_EMAIL=your_own_email@example.com
```

That's it — no code changes needed. Customer confirmations and your internal
new-lead notification will both start sending for real.

## Deploy it live (~10 minutes, Render.com)

1. Push this folder to a new GitHub repo.
2. Go to render.com → New → Web Service → connect the repo.
3. Render auto-detects `requirements.txt` and the `Procfile`. Build command:
   `pip install -r requirements.txt`. Start command: already set via Procfile
   (`gunicorn app:app`).
4. In Render's dashboard, add the same environment variables as above
   (RESEND_API_KEY, FROM_EMAIL, ADMIN_EMAIL) plus a `SECRET_KEY` (any random
   string).
5. Deploy. Render gives you a public URL like `moteevated-quotes.onrender.com`
   — that's the link you send to real businesses.

Note: Render's free tier spins down after inactivity and takes ~30s to wake
up on the first request — fine for testing/demos, worth upgrading if this
becomes a real client's live tool.

## Checklist status

- [x] Working quote form with server-side validation
- [x] Python/Flask backend
- [x] SQLite database storing every submission
- [x] Lead dashboard with filterable status counts
- [x] Status pipeline (New → Reviewing → Quoted → Won/Lost)
- [x] Customer confirmation email (with local-file fallback until configured)
- [x] Internal new-lead notification (same fallback)
- [x] Deploy-ready (Procfile + requirements.txt)
- [ ] You: deploy it, test from your phone, test from a different browser
- [ ] Not built yet, and not needed until Phase 6+: AI extraction of free-text orders

## Why it's built this way

- No JS framework — the bottleneck was never the frontend, it was mailto reliability.
- SQLite instead of Postgres — zero setup, upgrade only if you outgrow single-file writes.
- Email failures never block a form submission — a broken API key logs to a file instead of crashing the customer's request.
