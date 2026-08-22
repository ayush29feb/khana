-- Khana core schema (migrated from SQLite).
--
-- This is the canonical definition of the database. The CLI's SQLAlchemy
-- models (cli/food_tracker/models.py) mirror it and will create the same
-- tables via create_all() if you point Khana at an empty database, but this
-- file is what gets applied to Supabase.

create table if not exists public.food_catalog (
  id                   serial primary key,
  name                 text not null,
  brand                text not null default '',
  serving_size_g       double precision not null,
  protein_per_serving  double precision not null,
  carbs_per_serving    double precision not null,
  fat_per_serving      double precision not null,
  calories_per_serving double precision not null,
  health_notes         text,
  label_photo_path     text,
  category             text,
  constraint uq_catalog_name_brand unique (name, brand)
);

create table if not exists public.meals (
  id          serial primary key,
  logged_at   timestamp not null,
  name        text not null,
  protein_g   double precision not null,
  carbs_g     double precision not null,
  fat_g       double precision not null,
  calories    double precision,
  is_estimate boolean not null default false,
  notes       text,
  photo_path  text
);

create index if not exists idx_meals_logged_at on public.meals (logged_at);

create table if not exists public.pantry_transactions (
  id          serial primary key,
  catalog_id  integer not null references public.food_catalog (id),
  delta       double precision not null,
  reason      varchar(7) not null,
  meal_id     integer references public.meals (id),
  occurred_at timestamp not null,
  constraint ck_pantry_transactions_reason
    check (reason in ('grocery', 'meal', 'expired', 'manual'))
);

create index if not exists idx_pantry_catalog_id on public.pantry_transactions (catalog_id);

create table if not exists public.goals (
  id         serial primary key,
  name       text not null,
  start_date date not null,
  end_date   date not null,
  protein_g  double precision,
  carbs_g    double precision,
  fat_g      double precision,
  calories   double precision
);

-- Derived pantry balance, one row per catalog item with stock on hand.
create or replace view public.pantry
with (security_invoker = true) as
select
  c.id   as catalog_id,
  c.name,
  c.brand,
  c.category,
  c.protein_per_serving,
  c.carbs_per_serving,
  c.fat_per_serving,
  c.health_notes,
  sum(t.delta)                         as servings_remaining,
  sum(t.delta) * c.protein_per_serving as protein_available
from public.pantry_transactions t
join public.food_catalog c on c.id = t.catalog_id
group by
  c.id, c.name, c.brand, c.category,
  c.protein_per_serving, c.carbs_per_serving, c.fat_per_serving, c.health_notes
having sum(t.delta) >= 0.05;

-- Khana is a single-user app that connects with the Postgres role directly.
-- Nothing should reach these tables through the public PostgREST API, so RLS
-- is enabled with no policies (deny-all for anon/authenticated) and the
-- API roles have their grants revoked.
alter table public.food_catalog        enable row level security;
alter table public.meals               enable row level security;
alter table public.pantry_transactions enable row level security;
alter table public.goals               enable row level security;

revoke all on public.food_catalog, public.meals, public.pantry_transactions,
                public.goals, public.pantry
  from anon, authenticated;
