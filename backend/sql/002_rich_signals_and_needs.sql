-- Rich mood interpretation, daily work tracking, and elder needs/stock requests

alter table public.call_signals
  add column if not exists mood_reason text,
  add column if not exists daily_activities jsonb not null default '[]'::jsonb,
  add column if not exists elder_needs jsonb not null default '[]'::jsonb;

create table if not exists public.elder_needs (
  id uuid primary key default gen_random_uuid(),
  elder_id uuid not null references public.elders(id) on delete cascade,
  call_id uuid references public.calls(id) on delete set null,
  item text not null,
  category text not null default 'other' check (category in ('medicine', 'repair', 'food_stock', 'other')),
  urgency text not null default 'normal' check (urgency in ('normal', 'urgent')),
  quote text,
  status text not null default 'open' check (status in ('open', 'fulfilled')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists elder_needs_elder_status_idx
  on public.elder_needs (elder_id, status, created_at desc);

alter table public.elder_needs enable row level security;
