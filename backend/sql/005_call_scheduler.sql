-- Automated outbound call scheduler jobs (daily check-ins, due reminder calls, manual test rings)

create table if not exists public.scheduled_calls (
  id uuid primary key default gen_random_uuid(),
  elder_id uuid not null references public.elders(id) on delete cascade,
  reminder_id uuid references public.elder_reminders(id) on delete set null,
  schedule_date_ist date not null,
  scheduled_for timestamptz not null,
  kind text not null check (kind in ('daily_checkin', 'reminder_call', 'manual_ring')),
  channel text not null default 'in_app' check (channel in ('in_app', 'twilio')),
  status text not null default 'pending' check (
    status in ('pending', 'ringing', 'answered', 'missed', 'skipped_no_consent', 'cancelled')
  ),
  attempt_count integer not null default 0 check (attempt_count >= 0),
  reminder_instruction text,
  external_call_sid text,
  error_message text,
  dispatched_at timestamptz,
  completed_at timestamptz,
  call_id uuid references public.calls(id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create unique index if not exists scheduled_calls_daily_unique_idx
  on public.scheduled_calls (elder_id, schedule_date_ist)
  where kind = 'daily_checkin';

create unique index if not exists scheduled_calls_reminder_unique_idx
  on public.scheduled_calls (reminder_id, schedule_date_ist)
  where reminder_id is not null;

create index if not exists scheduled_calls_pending_due_idx
  on public.scheduled_calls (status, scheduled_for asc)
  where status in ('pending', 'ringing');

create index if not exists scheduled_calls_elder_recent_idx
  on public.scheduled_calls (elder_id, scheduled_for desc);

alter table public.scheduled_calls enable row level security;
