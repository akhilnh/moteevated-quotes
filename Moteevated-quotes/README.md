# Moteevated Quote Intake & Lead Management System

Flask quote intake, SQLite lead storage, email notifications, and a password-protected staff dashboard.

## Project layout
The application lives in `Moteevated-quotes/`. When deploying this repository to Render, set **Root Directory** to `Moteevated-quotes`.

## Run locally
From the `Moteevated-quotes` directory:

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000` for the public quote form. The private dashboard is at `/dashboard`. Configure `ADMIN_USERNAME` and `ADMIN_PASSWORD` before signing in. If either is missing, the dashboard stays disabled.

## Environment variables
- `SECRET_KEY`: random secret for signing sessions; required in production.
- `ADMIN_USERNAME`, `ADMIN_PASSWORD`: dashboard credentials.
- `DATABASE_PATH`: optional SQLite path; use persistent storage in production.
- `RESEND_API_KEY`, `FROM_EMAIL`: Resend email configuration.
- `ADMIN_EMAIL`: optional staff notification recipient.
- `COOKIE_SECURE`: set to `true` when served over HTTPS.
- `EMAIL_LOG_PATH`: optional email-failure log path.

Never commit secrets to GitHub or paste them into chat. Enter them directly in the hosting provider's private environment settings.

## Deploy to Render
1. Create a Web Service and connect this repository.
2. Set **Root Directory** to `Moteevated-quotes`.
3. Build command: `pip install -r requirements.txt`.
4. Start command: `gunicorn app:app`.
5. Add environment variables above, using unique values for the secret and dashboard credentials.
6. Add a persistent disk mounted at `/var/data`; set `DATABASE_PATH=/var/data/quotes.db` and `EMAIL_LOG_PATH=/var/data/emails_log.txt`.
7. Set `COOKIE_SECURE=true` after HTTPS is active.
8. Deploy and test the public form and private dashboard with a test enquiry.

**Do not use this for real customer enquiries until persistent storage, email delivery, dashboard login, and the business owner's approval of form/data handling are confirmed.** SQLite on ephemeral storage can lose data on restarts or redeploys.

## Capabilities
- Validated customer quote form and SQLite enquiry storage.
- Customer confirmation and staff notification through Resend.
- Email failure logging without discarding saved enquiries.
- Private dashboard with login, logout, filters, status counts, and status updates.
- CSRF checks on POST forms and configurable persistent database path.

This is a demonstration/pilot application, not a claim of production certification or guaranteed email delivery.