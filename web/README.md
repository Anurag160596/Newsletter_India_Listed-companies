# The 5-Minute Investor — Web (Vercel)

A minimal Next.js (App Router) app that handles **subscribe → confirm → unsubscribe**,
backed by Supabase. Deploy to Vercel; the daily Python agent reads the same
Supabase `subscribers` table to know who to email.

## Routes
| Route | Method | Purpose |
|---|---|---|
| `/` | GET | Landing page + subscribe form (double opt-in, honeypot bot guard) |
| `/api/subscribe` | POST | Insert/refresh a `pending` subscriber, email a confirm link |
| `/api/confirm?token=…` | GET | Flip `pending → active` (link from the confirmation email) |
| `/api/unsubscribe?token=…` | GET | Flip `→ unsubscribed` (link in every newsletter footer) |

## Setup

1. **Create the DB table** — run [`../supabase/schema.sql`](../supabase/schema.sql)
   in Supabase ▸ SQL Editor.
2. **Env vars** — copy `.env.example` to `.env.local` (local) or set them in
   Vercel ▸ Settings ▸ Environment Variables:
   - `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`
   - `RESEND_API_KEY`, `FROM_NAME`, `FROM_EMAIL` (for the confirmation email)
   - `SITE_URL` (optional on Vercel — falls back to the request origin)
3. **Run locally**
   ```bash
   cd web
   npm install
   npm run dev        # http://localhost:3000
   ```
4. **Deploy** — import the repo into Vercel and set the **Root Directory** to
   `web/`. Vercel auto-detects Next.js.

## How it connects to the newsletter
The Python agent (repo root) reads active subscribers straight from this same
Supabase table when `SUBSCRIBER_SOURCE=supabase`. Set these on the **GitHub
Actions** side too: `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, and `SITE_URL`
(so unsubscribe links in the emails point back here).

## Security notes
- The `service_role` key is **server-only** — it's used exclusively in API route
  handlers (`runtime = "nodejs"`), never shipped to the browser.
- RLS is enabled on `subscribers` with no anon policies, so the list can't be
  read from the client even if the anon key leaks.
- Bot protection is a honeypot field for now. For higher volume, add Cloudflare
  Turnstile or hCaptcha to `/api/subscribe`.
