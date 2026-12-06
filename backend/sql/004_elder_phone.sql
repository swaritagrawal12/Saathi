-- Store elder phone number for direct family calling (phone dialer / WhatsApp)

alter table public.elders
  add column if not exists phone text;
