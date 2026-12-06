-- Initial Saathi schema for Supabase Postgres + pgvector
-- Applied via Supabase MCP migration: initial_saathi_schema

create extension if not exists vector with schema extensions;

create table public.elders (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  preferred_language text not null default 'Hinglish',
  call_time text not null default '10:00',
  medicines jsonb not null default '[]'::jsonb,
  interests jsonb not null default '[]'::jsonb,
  family_contacts jsonb not null default '[]'::jsonb,
  consent_date timestamptz,
  created_at timestamptz not null default now()
);

create table public.calls (
  id uuid primary key default gen_random_uuid(),
  elder_id uuid not null references public.elders(id) on delete cascade,
  started_at timestamptz not null default now(),
  duration_seconds integer check (duration_seconds is null or duration_seconds >= 0),
  transcript jsonb not null default '[]'::jsonb,
  summary text,
  status text not null default 'done' check (status in ('done', 'missed', 'cut_off', 'in_progress'))
);

create index calls_elder_started_idx on public.calls (elder_id, started_at desc);

create table public.call_signals (
  id uuid primary key default gen_random_uuid(),
  call_id uuid not null unique references public.calls(id) on delete cascade,
  elder_id uuid not null references public.elders(id) on delete cascade,
  mood smallint check (mood is null or mood between 1 and 5),
  sleep text,
  meals text,
  meds_taken text not null default 'unknown' check (meds_taken in ('yes', 'no', 'unknown')),
  pain_sites jsonb not null default '[]'::jsonb,
  confusion_markers jsonb not null default '[]'::jsonb,
  red_flags jsonb not null default '[]'::jsonb,
  evidence_quotes jsonb not null default '{}'::jsonb,
  confidence numeric(3, 2) check (confidence is null or confidence between 0 and 1),
  created_at timestamptz not null default now()
);

create index call_signals_elder_created_idx on public.call_signals (elder_id, created_at desc);

create table public.memories (
  id uuid primary key default gen_random_uuid(),
  elder_id uuid not null references public.elders(id) on delete cascade,
  fact text not null,
  type text not null check (type in ('profile', 'event', 'follow_up')),
  status text not null default 'open' check (status in ('open', 'closed', 'faded')),
  first_seen timestamptz not null default now(),
  last_confirmed timestamptz not null default now(),
  embedding extensions.vector(768)
);

create index memories_elder_type_status_idx
  on public.memories (elder_id, type, status, last_confirmed desc);

create index memories_embedding_hnsw_idx
  on public.memories using hnsw (embedding extensions.vector_cosine_ops);

create table public.baselines (
  id uuid primary key default gen_random_uuid(),
  elder_id uuid not null references public.elders(id) on delete cascade,
  signal text not null,
  avg_14d numeric(6, 3),
  spread numeric(6, 3),
  updated_at timestamptz not null default now(),
  unique (elder_id, signal)
);

create table public.alerts (
  id uuid primary key default gen_random_uuid(),
  elder_id uuid not null references public.elders(id) on delete cascade,
  type text not null,
  severity text not null check (severity in ('info', 'warning', 'critical')),
  message text not null,
  evidence_call_ids uuid[] not null default '{}',
  status text not null default 'open' check (status in ('open', 'seen', 'resolved')),
  created_at timestamptz not null default now()
);

create index alerts_elder_status_created_idx
  on public.alerts (elder_id, status, created_at desc);

alter table public.elders enable row level security;
alter table public.calls enable row level security;
alter table public.call_signals enable row level security;
alter table public.memories enable row level security;
alter table public.baselines enable row level security;
alter table public.alerts enable row level security;
