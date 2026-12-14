-- Visitor feedback for the ShieldLab website (web/src/app/feedback).
-- Anyone may insert a row; nobody can read rows through the public API (no select policy),
-- so reviews are only visible in the Supabase dashboard.
create table if not exists public.shieldlab_feedback (
  id bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  rating smallint check (rating between 1 and 5),
  role text check (char_length(role) <= 40),
  used text[] check (cardinality(used) <= 5),
  message text check (char_length(message) <= 4000),
  email text check (char_length(email) <= 200),
  lang text check (lang in ('en', 'ar')),
  check (rating is not null or char_length(coalesce(message, '')) > 0)
);

alter table public.shieldlab_feedback enable row level security;

drop policy if exists "Visitors can send feedback" on public.shieldlab_feedback;
create policy "Visitors can send feedback" on public.shieldlab_feedback
  for insert to anon with check (true);
