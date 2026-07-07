-- Munshi AI — migration 0001: full schema (PLAN §5)
-- Multi-tenant single DB. business_id on every tenant row. RLS on every tenant table.
-- Store UTC; render Asia/Karachi in app. Money: integer paisa (PKR).

create extension if not exists "pgcrypto";
create extension if not exists "btree_gist";   -- for the EXCLUDE anti-double-book constraint

-- pgvector for KB embeddings: present on Supabase; optional on bare Postgres
-- (CI / local dev) where the agent falls back to keyword KB search.
do $$
begin
  if exists (select 1 from pg_available_extensions where name = 'vector') then
    execute 'create extension if not exists "vector"';
  else
    raise notice 'pgvector unavailable — kb_documents.embedding will be skipped';
  end if;
end $$;

-- ── enums ────────────────────────────────────────────────────────────────────
create type vertical_t        as enum ('salon','clinic','academy','other');
create type member_role_t     as enum ('owner','staff');
create type business_status_t as enum ('onboarding','active','paused','churned');
create type msg_direction_t   as enum ('inbound','outbound');
create type msg_category_t    as enum ('service','utility','marketing','auth');
create type msg_status_t      as enum ('queued','sent','delivered','read','failed',
                                       'blocked_marketing_cap','suppressed');
create type booking_status_t  as enum ('hold','pending_deposit','confirmed','completed',
                                       'no_show','cancelled');
create type deposit_state_t   as enum ('none','requested','claimed','verified','refunded');
create type booking_source_t  as enum ('bot','owner','dashboard');
create type waitlist_status_t as enum ('waiting','offered','accepted','expired','cancelled');
create type template_status_t as enum ('draft','pending','approved','rejected');

-- ── core tenancy ─────────────────────────────────────────────────────────────
create table businesses (
  id              uuid primary key default gen_random_uuid(),
  name            text not null,
  vertical        vertical_t not null default 'other',
  owner_user_id   uuid,                          -- supabase auth.users id
  waba_id         text,
  phone_number_id text unique,                   -- webhook tenant-routing key
  wa_display_number text,
  default_lang    text not null default 'ur_roman' check (default_lang in ('en','ur','ur_roman')),
  timezone        text not null default 'Asia/Karachi',
  ramadan_mode    boolean not null default false,
  friday_gap      boolean not null default true, -- PK default: Friday-prayer gap 12:30–14:30
  review_mode     boolean not null default false,-- bot drafts, owner taps send (risk §10)
  google_review_url text,
  status          business_status_t not null default 'onboarding',
  plan            text not null default 'starter',
  paused_until    timestamptz,                   -- business-wide bot pause ("bot band karo")
  created_at      timestamptz not null default now()
);

create table business_members (
  business_id uuid not null references businesses(id) on delete cascade,
  user_id     uuid,
  role        member_role_t not null default 'staff',
  wa_phone    text,                              -- owner-command allowlist (E.164 +92…)
  primary key (business_id, wa_phone)
);

-- ── staff & services (D8) ────────────────────────────────────────────────────
create table staff (
  id          uuid primary key default gen_random_uuid(),
  business_id uuid not null references businesses(id) on delete cascade,
  name        text not null,
  title       text,
  services    uuid[] not null default '{}',
  color       text not null default '#0ea5e9',
  active      boolean not null default true
);

create table staff_hours (
  staff_id  uuid not null references staff(id) on delete cascade,
  weekday   smallint not null check (weekday between 0 and 6),  -- 0=Monday
  start_min smallint not null check (start_min between 0 and 1439),
  end_min   smallint not null check (end_min between 1 and 1440),
  check (end_min > start_min),
  primary key (staff_id, weekday, start_min)
);

create table staff_time_off (
  id        uuid primary key default gen_random_uuid(),
  staff_id  uuid not null references staff(id) on delete cascade,
  starts_at timestamptz not null,
  ends_at   timestamptz not null,
  reason    text,
  check (ends_at > starts_at)
);

create table services (
  id                uuid primary key default gen_random_uuid(),
  business_id       uuid not null references businesses(id) on delete cascade,
  name_en           text not null,
  name_ur           text,
  duration_min      smallint not null check (duration_min > 0),
  price_paisa       bigint not null default 0 check (price_paisa >= 0),
  deposit_paisa     bigint not null default 0 check (deposit_paisa >= 0),
  buffer_min        smallint not null default 0 check (buffer_min >= 0),
  rebook_after_days smallint,                    -- D7 cadence; null = no rebook nudge
  active            boolean not null default true
);

-- ── customers & conversations ────────────────────────────────────────────────
create table customers (
  id           uuid primary key default gen_random_uuid(),
  business_id  uuid not null references businesses(id) on delete cascade,
  wa_phone     text not null,                    -- normalized +92…
  name         text,
  lang_pref    text check (lang_pref in ('en','ur','ur_roman')),
  notes        text,
  tags         text[] not null default '{}',
  opted_out    boolean not null default false,   -- STOP / "band karo" suppression (D7)
  created_at   timestamptz not null default now(),
  last_seen_at timestamptz,
  unique (business_id, wa_phone)
);

create table conversations (
  id                uuid primary key default gen_random_uuid(),
  business_id       uuid not null references businesses(id) on delete cascade,
  customer_id       uuid not null references customers(id) on delete cascade,
  state             jsonb not null default '{}',   -- langgraph checkpoint state
  window_expires_at timestamptz,                   -- 24h CSW (F3): last inbound + 24h
  fep_expires_at    timestamptz,                   -- 72h free entry point (F4)
  paused_until      timestamptz,                   -- human takeover (D5), per-customer
  needs_human       boolean not null default false,
  misunderstand_count smallint not null default 0,
  updated_at        timestamptz not null default now(),
  unique (business_id, customer_id)
);

create table messages (
  id              uuid primary key default gen_random_uuid(),
  business_id     uuid not null references businesses(id) on delete cascade,
  conversation_id uuid not null references conversations(id) on delete cascade,
  direction       msg_direction_t not null,
  wa_message_id   text unique,                    -- DB-level dedupe backstop
  type            text not null default 'text',   -- text|interactive|template|image|…
  body            text,
  template_name   text,
  category        msg_category_t,                 -- null for inbound
  in_window       boolean,
  est_cost_paisa  bigint not null default 0,      -- D3 fees-saved ledger input
  status          msg_status_t not null default 'queued',
  error_code      text,
  created_at      timestamptz not null default now()
);
create index messages_conv_idx on messages (conversation_id, created_at desc);
create index messages_biz_created_idx on messages (business_id, created_at desc);

-- ── bookings (D6/D8) ─────────────────────────────────────────────────────────
create table bookings (
  id              uuid primary key default gen_random_uuid(),
  business_id     uuid not null references businesses(id) on delete cascade,
  customer_id     uuid not null references customers(id) on delete cascade,
  service_id      uuid not null references services(id),
  staff_id        uuid not null references staff(id),
  starts_at       timestamptz not null,
  ends_at         timestamptz not null,
  status          booking_status_t not null default 'hold',
  hold_expires_at timestamptz,
  deposit_state   deposit_state_t not null default 'none',
  deposit_txn_ref text,
  reminder_stage  smallint not null default 0,    -- ladder progress: 0 none, 1 @48h, 2 @3h, 3 final
  confirmed_by_customer boolean not null default false,
  source          booking_source_t not null default 'bot',
  created_at      timestamptz not null default now(),
  check (ends_at > starts_at),
  -- Double-booking is impossible at the DB level, not just app level:
  -- overlapping time ranges for the same staff member are excluded for every
  -- live status (holds included; cancelled/no_show free the slot).
  constraint no_double_book exclude using gist (
    staff_id with =,
    tstzrange(starts_at, ends_at) with &&
  ) where (status in ('hold','pending_deposit','confirmed'))
);
create index bookings_biz_start_idx on bookings (business_id, starts_at);
create index bookings_hold_expiry_idx on bookings (hold_expires_at) where status = 'hold';

create table waitlist (
  id           uuid primary key default gen_random_uuid(),
  business_id  uuid not null references businesses(id) on delete cascade,
  customer_id  uuid not null references customers(id) on delete cascade,
  service_id   uuid not null references services(id),
  staff_id     uuid references staff(id),
  window_start timestamptz not null,
  window_end   timestamptz not null,
  status       waitlist_status_t not null default 'waiting',
  offered_booking_id uuid references bookings(id),
  offer_expires_at   timestamptz,
  created_at   timestamptz not null default now(),
  check (window_end > window_start)
);

-- ── knowledge base (RAG) & templates ────────────────────────────────────────
create table kb_documents (
  id          uuid primary key default gen_random_uuid(),
  business_id uuid not null references businesses(id) on delete cascade,
  title       text not null,
  content     text not null,
  lang        text not null default 'en' check (lang in ('en','ur','ur_roman')),
  updated_at  timestamptz not null default now()
);
do $$
begin
  if exists (select 1 from pg_extension where extname = 'vector') then
    execute 'alter table kb_documents add column embedding vector(1536)';
    execute 'create index kb_documents_embedding_idx on kb_documents
             using ivfflat (embedding vector_cosine_ops) with (lists = 100)';
  end if;
end $$;

create table templates (
  id                 uuid primary key default gen_random_uuid(),
  business_id        uuid not null references businesses(id) on delete cascade,
  name               text not null,
  meta_template_name text,
  category           msg_category_t not null,
  lang               text not null default 'en',
  body               text not null,
  variables          jsonb not null default '[]',
  meta_status        template_status_t not null default 'draft',
  synced_at          timestamptz,
  unique (business_id, name)
);

-- ── platform economics (F6) ──────────────────────────────────────────────────
create table platform_rates (
  country        text not null,
  category       msg_category_t not null,
  rate_paisa     bigint not null,
  effective_from date not null,
  is_placeholder boolean not null default false,  -- [VERIFY V2] until real rate card synced
  primary key (country, category, effective_from)
);

-- ── audit, billing, suppression ──────────────────────────────────────────────
create table events (
  id          uuid primary key default gen_random_uuid(),
  business_id uuid references businesses(id) on delete cascade,
  type        text not null,
  payload     jsonb not null default '{}',
  created_at  timestamptz not null default now()
);
create index events_biz_type_idx on events (business_id, type, created_at desc);

create table subscriptions (
  business_id        uuid primary key references businesses(id) on delete cascade,
  plan               text not null default 'starter',
  status             text not null default 'trial',
  current_period_end timestamptz,
  provider_ref       text
);

-- ── RLS: every tenant table ──────────────────────────────────────────────────
-- Dashboard hits PostgREST with the user's JWT; membership decides visibility.
-- The api/worker services use the service_role key (bypasses RLS by design).

-- auth.uid() shim for bare Postgres (CI/local). On Supabase the real auth
-- schema already exists and this block is a no-op.
do $$
begin
  if not exists (select 1 from pg_namespace where nspname = 'auth') then
    create schema auth;
    execute $f$create function auth.uid() returns uuid
             language sql stable as 'select null::uuid'$f$;
  end if;
end $$;

create or replace function is_member(biz uuid) returns boolean
language sql stable security definer set search_path = public as $$
  select exists (
    select 1 from business_members m
    where m.business_id = biz and m.user_id = auth.uid()
  ) or exists (
    select 1 from businesses b
    where b.id = biz and b.owner_user_id = auth.uid()
  );
$$;

alter table businesses       enable row level security;
alter table business_members enable row level security;
alter table staff            enable row level security;
alter table staff_hours      enable row level security;
alter table staff_time_off   enable row level security;
alter table services         enable row level security;
alter table customers        enable row level security;
alter table conversations    enable row level security;
alter table messages         enable row level security;
alter table bookings         enable row level security;
alter table waitlist         enable row level security;
alter table kb_documents     enable row level security;
alter table templates        enable row level security;
alter table events           enable row level security;
alter table subscriptions    enable row level security;

create policy biz_select on businesses for select using (is_member(id));
create policy biz_update on businesses for update using (owner_user_id = auth.uid());

create policy members_all on business_members for all
  using (is_member(business_id)) with check (is_member(business_id));

-- one uniform policy per remaining tenant table
do $$
declare t text;
begin
  foreach t in array array['staff','services','customers','conversations',
                           'messages','bookings','waitlist','kb_documents','templates',
                           'events','subscriptions']
  loop
    execute format(
      'create policy %I_tenant on %I for all using (is_member(business_id)) with check (is_member(business_id));',
      t, t);
  end loop;
end $$;

-- staff_hours / staff_time_off have no business_id column; join through staff
create policy staff_hours_tenant on staff_hours for all
  using (exists (select 1 from staff s where s.id = staff_id and is_member(s.business_id)))
  with check (exists (select 1 from staff s where s.id = staff_id and is_member(s.business_id)));

create policy staff_time_off_tenant on staff_time_off for all
  using (exists (select 1 from staff s where s.id = staff_id and is_member(s.business_id)))
  with check (exists (select 1 from staff s where s.id = staff_id and is_member(s.business_id)));

-- platform_rates is global read-only reference data
alter table platform_rates enable row level security;
create policy rates_read on platform_rates for select using (true);

-- ── retention / PII (PLAN §5): redact message bodies older than 180 days ────
create or replace function redact_old_messages() returns integer
language plpgsql security definer set search_path = public as $$
declare n integer;
begin
  update messages set body = '[redacted]'
  where created_at < now() - interval '180 days'
    and body is distinct from '[redacted]';
  get diagnostics n = row_count;
  return n;
end $$;

-- placeholder PK rates until sync_rate_card loads the live Meta rate card [VERIFY V2]
insert into platform_rates (country, category, rate_paisa, effective_from, is_placeholder) values
  ('PK', 'service',   0,    '2025-07-01', true),
  ('PK', 'utility',   1200, '2025-07-01', true),
  ('PK', 'auth',      1000, '2025-07-01', true),
  ('PK', 'marketing', 7000, '2025-07-01', true);
