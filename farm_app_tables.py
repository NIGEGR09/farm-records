"""The 3 tables for the farmer's own records (used by farm_app.py and 3_upload_to_supabase.py)."""

TABLES_SQL = """
create table if not exists public.farm_sales (
  id bigserial primary key, sale_date date not null, crop text not null, field text,
  quantity_kg double precision not null, price_jod_per_kg double precision not null,
  revenue_jod double precision generated always as (quantity_kg * price_jod_per_kg) stored,
  sold_to text, note text, created_at timestamptz default now());
create table if not exists public.farm_expenses (
  id bigserial primary key, expense_date date not null, category text not null, crop text,
  field text, amount_jod double precision not null, note text, created_at timestamptz default now());
create table if not exists public.farm_harvests (
  id bigserial primary key, harvest_date date not null, crop text not null, field text,
  quantity_kg double precision not null, note text, created_at timestamptz default now());
alter table public.farm_sales enable row level security;
alter table public.farm_expenses enable row level security;
alter table public.farm_harvests enable row level security;
"""
