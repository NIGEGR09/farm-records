"""The farm's own tables (used by farm_app.py and 3_upload_to_supabase.py). Created once, never deleted."""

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
-- Warehouse: one row per item, and one row every time stock comes in or goes out.
-- What is left = everything in minus everything out, so the number can always be checked.
create table if not exists public.stock_items (
  id bigserial primary key, name text not null unique, category text not null, unit text not null,
  min_qty double precision not null default 0, created_at timestamptz default now());
create table if not exists public.stock_moves (
  id bigserial primary key, item_id bigint not null references public.stock_items(id) on delete cascade,
  move_date date not null, kind text not null check (kind in ('in','out')), reason text not null,
  quantity double precision not null check (quantity > 0),
  unit_cost_jod double precision not null check (unit_cost_jod >= 0),
  crop text, note text, expense_id bigint references public.farm_expenses(id) on delete set null,
  created_at timestamptz default now());
create index if not exists stock_moves_item on public.stock_moves(item_id);
alter table public.farm_sales enable row level security;
alter table public.farm_expenses enable row level security;
alter table public.farm_harvests enable row level security;
alter table public.stock_items enable row level security;
alter table public.stock_moves enable row level security;
"""
