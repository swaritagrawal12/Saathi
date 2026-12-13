-- Per-elder hashed Family Access PIN (protects switching from Elder Mode to Family Dashboard)

alter table public.elders
  add column if not exists family_pin_hash text;
