-- ShieldLab website (shieldlab-app.vercel.app): visitor feedback.
-- Applied to the Supabase project as migration `shieldlab_feedback`.
-- Kept in its own schema, separate from anything else in the project. The schema is not exposed
-- to the API; visitors can only call public.shieldlab_submit_feedback, which inserts one row.
-- Read the reviews in the dashboard: Table editor -> schema "shieldlab" -> feedback.
create schema if not exists shieldlab;
comment on schema shieldlab is 'ShieldLab website only (visitor feedback). Not part of RSO SaaS.';
revoke all on schema shieldlab from public, anon, authenticated;

create table shieldlab.feedback (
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
comment on table shieldlab.feedback is 'ShieldLab website visitor feedback (web/src/app/feedback).';
alter table shieldlab.feedback enable row level security;
revoke all on shieldlab.feedback from public, anon, authenticated;

create or replace function public.shieldlab_submit_feedback(
  p_rating smallint default null,
  p_role text default null,
  p_used text[] default '{}',
  p_message text default null,
  p_email text default null,
  p_lang text default 'en'
) returns void
language sql
security definer
set search_path = ''
as $$
  insert into shieldlab.feedback (rating, role, used, message, email, lang)
  values (p_rating, p_role, p_used, p_message, p_email, p_lang);
$$;
comment on function public.shieldlab_submit_feedback is 'ShieldLab website only: stores one visitor feedback row in shieldlab.feedback.';
revoke all on function public.shieldlab_submit_feedback from public;
grant execute on function public.shieldlab_submit_feedback to anon, authenticated;
