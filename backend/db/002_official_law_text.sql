-- Run after 001. The table now holds our summaries and the official law text.
-- A summary and its law text share a citation, and long sections have several parts, so the citation is not unique.
alter table public.law_passages
  add column kind text not null default 'summary' check (kind in ('summary', 'official')),
  add column as_on date,
  drop constraint law_passages_citation_anchor_key;
