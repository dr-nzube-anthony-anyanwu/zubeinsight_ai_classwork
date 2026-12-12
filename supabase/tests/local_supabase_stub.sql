-- A tiny stand-in for the parts of Supabase the Week 10 migration uses, so the
-- migration and its access rules can be tested on a plain local PostgreSQL
-- (see run-local-rls-check.ps1). NEVER run this on the real Supabase project:
-- Supabase already has these schemas, roles and functions.

create role anon nologin;
create role authenticated nologin;

create schema auth;
create table auth.users (
    id uuid primary key,
    email text,
    raw_user_meta_data jsonb not null default '{}'::jsonb
);

-- In Supabase, auth.uid() reads the verified user id from the request's JWT
-- (the same two settings are read here). rls_check.sql sets claim.sub by
-- hand; PostgREST (run-local-rest-check.ps1) sets request.jwt.claims.
create function auth.uid() returns uuid language sql stable as $$
    select coalesce(
        nullif(current_setting('request.jwt.claim.sub', true), ''),
        nullif(current_setting('request.jwt.claims', true), '')::jsonb ->> 'sub'
    )::uuid
$$;

create schema storage;
create table storage.buckets (
    id text primary key,
    name text not null,
    public boolean not null default false,
    file_size_limit bigint,
    allowed_mime_types text[]
);
create table storage.objects (
    id uuid primary key default gen_random_uuid(),
    bucket_id text references storage.buckets (id),
    name text not null
);
alter table storage.objects enable row level security;

-- Folder names of an object path: 'a/b/c.pdf' -> {a,b}.
create function storage.foldername(name text) returns text[] language sql immutable as $$
    select (string_to_array(name, '/'))[1:array_length(string_to_array(name, '/'), 1) - 1]
$$;

grant usage on schema public, auth, storage to anon, authenticated;
grant execute on function auth.uid() to anon, authenticated;
grant select, insert, delete on storage.objects to authenticated;
