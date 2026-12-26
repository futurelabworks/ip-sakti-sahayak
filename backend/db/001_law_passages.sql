-- Run once in a new Supabase project (SQL Editor).
create extension if not exists vector with schema extensions;

create table public.law_passages (
  id text primary key,
  citation_anchor text not null unique,
  act_name text not null,
  provision text not null,
  title text not null,
  jurisdiction text not null check (jurisdiction in ('IN','INT')),
  status text not null check (status in ('in_force','replaced','not_in_force')),
  last_checked date,
  source_url text,
  content text not null,
  content_hash text not null,
  embedding extensions.vector(1024) not null,
  updated_at timestamptz not null default now()
);

-- Only the backend, using its secret key, may read or write.
alter table public.law_passages enable row level security;
revoke all on public.law_passages from anon, authenticated;
grant select, insert, update, delete on public.law_passages to service_role;

create function public.match_law_passages(
  query_embedding extensions.vector(1024), p_jurisdiction text default null, match_count int default 10)
returns table (id text, similarity float)
language sql stable security invoker set search_path = ''
as $$
  select p.id, 1 - (p.embedding operator(extensions.<=>) query_embedding) as similarity
  from public.law_passages p
  where p_jurisdiction is null or p.jurisdiction = p_jurisdiction
  order by p.embedding operator(extensions.<=>) query_embedding
  limit least(match_count, 50);
$$;
revoke execute on function public.match_law_passages from public, anon, authenticated;
grant execute on function public.match_law_passages to service_role;
