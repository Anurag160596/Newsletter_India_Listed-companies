-- ─────────────────────────────────────────────────────────────
--  The 5-Minute Investor — Supabase schema
--  Run this once in Supabase ▸ SQL Editor (or via the CLI).
-- ─────────────────────────────────────────────────────────────

create extension if not exists "pgcrypto";  -- for gen_random_uuid()

create table if not exists public.subscribers (
    id                 uuid primary key default gen_random_uuid(),
    email              text not null unique,
    name               text default '',
    -- 'pending'  = signed up, not yet confirmed (double opt-in)
    -- 'active'   = confirmed, receives the newsletter
    -- 'unsubscribed' = opted out
    status             text not null default 'pending'
                       check (status in ('pending', 'active', 'unsubscribed')),
    confirm_token      uuid not null default gen_random_uuid(),
    unsubscribe_token  uuid not null default gen_random_uuid(),
    created_at         timestamptz not null default now(),
    confirmed_at       timestamptz,
    unsubscribed_at    timestamptz
);

-- Fast lookups by the daily job and the API routes.
create index if not exists subscribers_status_idx        on public.subscribers (status);
create index if not exists subscribers_confirm_token_idx  on public.subscribers (confirm_token);
create index if not exists subscribers_unsub_token_idx    on public.subscribers (unsubscribe_token);
create unique index if not exists subscribers_email_lower_idx on public.subscribers (lower(email));

-- Row-Level Security: lock the table down. All writes go through the API using
-- the service_role key (which bypasses RLS). The anon/public key can do nothing,
-- so the subscriber list can never be read or dumped from the browser.
alter table public.subscribers enable row level security;
-- (No policies for anon on purpose — deny by default.)

-- Optional: an archive of sent issues, so the web app can show past editions.
create table if not exists public.issues (
    id           uuid primary key default gen_random_uuid(),
    sent_on      date not null,
    company      text not null,
    ticker       text,
    subject      text,
    html         text,
    created_at   timestamptz not null default now(),
    unique (sent_on)
);
alter table public.issues enable row level security;
create policy "issues are publicly readable"
    on public.issues for select
    using (true);
