-- Family <-> Elder two-device pairing codes and registered device tokens (zero-cost in-app sync)

create table if not exists public.elder_pairing_codes (
  id uuid primary key default gen_random_uuid(),
  elder_id uuid not null references public.elders(id) on delete cascade,
  code text not null,
  status text not null default 'active' check (
    status in ('active', 'claimed', 'expired', 'revoked')
  ),
  created_by_role text not null default 'family',
  expires_at timestamptz not null,
  claimed_at timestamptz,
  claimed_device_id uuid,
  created_at timestamptz not null default now()
);

create unique index if not exists elder_pairing_codes_active_code_idx
  on public.elder_pairing_codes (code)
  where status = 'active';

create index if not exists elder_pairing_codes_elder_idx
  on public.elder_pairing_codes (elder_id, created_at desc);

create table if not exists public.paired_devices (
  id uuid primary key default gen_random_uuid(),
  elder_id uuid not null references public.elders(id) on delete cascade,
  device_role text not null check (device_role in ('elder', 'family')),
  device_label text not null default 'Saathi Device',
  device_token_hash text not null unique,
  active boolean not null default true,
  last_seen_at timestamptz not null default now(),
  created_at timestamptz not null default now()
);

create index if not exists paired_devices_elder_role_idx
  on public.paired_devices (elder_id, device_role, active);

alter table public.elder_pairing_codes enable row level security;
alter table public.paired_devices enable row level security;
