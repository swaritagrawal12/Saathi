-- Elder profile photos (avatar_url) and family instructions / scheduled reminder calls

alter table public.elders
  add column if not exists avatar_url text;

create table if not exists public.elder_reminders (
  id uuid primary key default gen_random_uuid(),
  elder_id uuid not null references public.elders(id) on delete cascade,
  instruction text not null,
  category text not null default 'routine' check (category in ('medicine', 'walk', 'meal', 'appointment', 'routine')),
  remind_at timestamptz,
  recurrence text not null default 'once' check (recurrence in ('once', 'daily')),
  status text not null default 'scheduled' check (status in ('scheduled', 'completed', 'cancelled')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists elder_reminders_elder_status_idx
  on public.elder_reminders (elder_id, status, remind_at asc nulls last, created_at desc);

alter table public.elder_reminders enable row level security;
