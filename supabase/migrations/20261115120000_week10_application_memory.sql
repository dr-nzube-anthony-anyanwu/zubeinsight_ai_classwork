-- ZANYRA Mini, Week 10: Database + Application Memory.
--
-- Users (Supabase Auth + profiles), Projects, Datasets, Analyses, Reports,
-- the ownership rules (Row Level Security) and two PRIVATE storage buckets.
--
-- How to apply: Supabase dashboard -> SQL Editor -> New query -> paste this
-- whole file -> Run. It is safe to run again: every statement checks first.
--
-- Ownership chain (the rule every policy below follows):
--   report -> analysis -> project -> owner (auth.users)
--   dataset -> project -> owner
-- Knowing an id is never enough: a row is visible only if the chain ends at
-- the signed-in user.

-- ---------------------------------------------------------------------------
-- 1. Profiles: application details for each Supabase Auth user.
--    Passwords live in Supabase Auth only. Never add a password column here.
-- ---------------------------------------------------------------------------
create table if not exists public.profiles (
    id uuid primary key references auth.users (id) on delete cascade,
    display_name text not null default ''
        check (char_length(display_name) <= 80),
    created_at timestamptz not null default now()
);

-- A profile row is created automatically when someone signs up.
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
    insert into public.profiles (id, display_name)
    values (
        new.id,
        left(coalesce(
            nullif(btrim(new.raw_user_meta_data ->> 'display_name'), ''),
            split_part(new.email, '@', 1),
            ''
        ), 80)
    )
    on conflict (id) do nothing;
    return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
    after insert on auth.users
    for each row execute function public.handle_new_user();

-- Accounts created before this migration also get a profile.
insert into public.profiles (id, display_name)
select id, left(coalesce(split_part(email, '@', 1), ''), 80)
from auth.users
on conflict (id) do nothing;

-- ---------------------------------------------------------------------------
-- 2. Projects: one user's workspace ("exercise book").
-- ---------------------------------------------------------------------------
create table if not exists public.projects (
    id uuid primary key default gen_random_uuid(),
    owner_id uuid not null default auth.uid(),
    name text not null
        check (char_length(btrim(name)) between 1 and 100),
    description text not null default ''
        check (char_length(description) <= 500),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint projects_owner_fk foreign key (owner_id)
        references auth.users (id) on delete cascade
);

create index if not exists projects_owner_created_idx
    on public.projects (owner_id, created_at desc);

-- ---------------------------------------------------------------------------
-- 3. Datasets: the uploaded file's record. The file itself is in the private
--    "datasets" bucket at storage_path; it is never stored in a table.
-- ---------------------------------------------------------------------------
create table if not exists public.datasets (
    -- Made by the backend, so the record, the stored file and the backend's
    -- local working copy all share one id.
    id uuid primary key,
    project_id uuid not null,
    filename text not null
        check (char_length(filename) between 1 and 150),
    size_bytes bigint not null check (size_bytes > 0),
    -- Fingerprint of the exact file, so two uploads can be told apart.
    sha256 text not null check (sha256 ~ '^[0-9a-f]{64}$'),
    storage_bucket text not null default 'datasets'
        check (storage_bucket = 'datasets'),
    storage_path text not null unique,
    -- Row/column counts, column names, missing values: the upload profile.
    profile jsonb not null,
    created_at timestamptz not null default now(),
    -- Named foreign keys: the REST API uses these names to pick a relationship.
    constraint datasets_project_fk foreign key (project_id)
        references public.projects (id) on delete cascade,
    -- Lets analyses point at (dataset, project) together; see below.
    constraint datasets_id_project_key unique (id, project_id)
);

create index if not exists datasets_project_created_idx
    on public.datasets (project_id, created_at desc);

-- ---------------------------------------------------------------------------
-- 4. Analyses: one run of the analytical workflow, with its saved results.
-- ---------------------------------------------------------------------------
create table if not exists public.analyses (
    id uuid primary key default gen_random_uuid(),
    project_id uuid not null,
    dataset_id uuid not null,
    -- Made by the browser for each click. The same request_id twice returns
    -- the first record instead of creating a duplicate.
    request_id uuid not null,
    status text not null default 'running'
        check (status in ('running', 'completed', 'needs_clarification', 'failed')),
    -- The columns, currency and duplicate choice the person selected.
    request_config jsonb not null,
    -- Structured agent output (numbers, definitions, warnings, chart files'
    -- storage paths). Never raw data rows and never file bytes.
    result_json jsonb,
    insight_json jsonb,
    error_message text check (char_length(error_message) <= 500),
    created_at timestamptz not null default now(),
    completed_at timestamptz,
    constraint analyses_project_fk foreign key (project_id)
        references public.projects (id) on delete cascade,
    -- The dataset must belong to the SAME project as the analysis.
    constraint analyses_dataset_fk foreign key (dataset_id, project_id)
        references public.datasets (id, project_id) on delete cascade,
    constraint analyses_request_key unique (project_id, request_id),
    -- "Completed" must mean the results really were saved.
    constraint analyses_completed_has_result check (
        status not in ('completed', 'needs_clarification') or result_json is not null
    ),
    constraint analyses_failed_has_reason check (
        status <> 'failed' or error_message is not null
    )
);

create index if not exists analyses_project_created_idx
    on public.analyses (project_id, created_at desc);
create index if not exists analyses_dataset_idx
    on public.analyses (dataset_id, project_id);

-- ---------------------------------------------------------------------------
-- 5. Reports: information ABOUT a report. The PDF is in the private
--    "artifacts" bucket at storage_path.
-- ---------------------------------------------------------------------------
create table if not exists public.reports (
    id uuid primary key default gen_random_uuid(),
    analysis_id uuid not null,
    request_id uuid not null,
    status text not null default 'generating'
        check (status in ('generating', 'ready', 'failed')),
    title text,
    storage_bucket text not null default 'artifacts'
        check (storage_bucket = 'artifacts'),
    -- A stable object path. Never an expiring signed URL.
    storage_path text unique,
    filename text,
    content_type text not null default 'application/pdf',
    size_bytes bigint check (size_bytes > 0),
    -- How the words were written: use_ai, mode, model, notice.
    options jsonb not null default '{}'::jsonb,
    error_message text check (char_length(error_message) <= 500),
    created_at timestamptz not null default now(),
    completed_at timestamptz,
    constraint reports_analysis_fk foreign key (analysis_id)
        references public.analyses (id) on delete cascade,
    constraint reports_request_key unique (analysis_id, request_id),
    -- "Ready" must mean a downloadable file exists.
    constraint reports_ready_has_file check (
        status <> 'ready' or (storage_path is not null and filename is not null)
    ),
    constraint reports_failed_has_reason check (
        status <> 'failed' or error_message is not null
    )
);

create index if not exists reports_analysis_created_idx
    on public.reports (analysis_id, created_at desc);

-- ---------------------------------------------------------------------------
-- 6. Keep projects.updated_at honest.
-- ---------------------------------------------------------------------------
create or replace function public.touch_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
    new.updated_at = now();
    return new;
end;
$$;

drop trigger if exists projects_touch_updated_at on public.projects;
create trigger projects_touch_updated_at
    before update on public.projects
    for each row execute function public.touch_updated_at();

-- A new analysis counts as an update to its project. SECURITY DEFINER so it
-- may touch updated_at, a column users themselves cannot write (see grants).
create or replace function public.touch_project_on_analysis()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
    update public.projects set updated_at = now() where id = new.project_id;
    return new;
end;
$$;

drop trigger if exists analyses_touch_project on public.analyses;
create trigger analyses_touch_project
    after insert on public.analyses
    for each row execute function public.touch_project_on_analysis();

-- ---------------------------------------------------------------------------
-- 7. Who may change which columns.
--    Signed-out visitors (anon) get nothing. Signed-in users may update only
--    the columns listed, so an ordinary update can never change a project's
--    owner or move an analysis/report to another project.
-- ---------------------------------------------------------------------------
revoke all on public.profiles, public.projects, public.datasets,
    public.analyses, public.reports from anon;
revoke all on public.profiles, public.projects, public.datasets,
    public.analyses, public.reports from authenticated;

grant select on public.profiles to authenticated;
grant update (display_name) on public.profiles to authenticated;

grant select, insert on public.projects to authenticated;
grant update (name, description) on public.projects to authenticated;

grant select, insert on public.datasets to authenticated;

grant select, insert on public.analyses to authenticated;
grant update (status, result_json, insight_json, error_message, completed_at)
    on public.analyses to authenticated;

grant select, insert on public.reports to authenticated;
grant update (status, title, storage_path, filename, size_bytes, options,
    error_message, completed_at)
    on public.reports to authenticated;

-- ---------------------------------------------------------------------------
-- 8. Row Level Security: which ROWS each signed-in user may see and change.
--    (select auth.uid()) is the verified user id from the request's token.
-- ---------------------------------------------------------------------------
alter table public.profiles enable row level security;
alter table public.projects enable row level security;
alter table public.datasets enable row level security;
alter table public.analyses enable row level security;
alter table public.reports enable row level security;

-- Profiles: your own only.
drop policy if exists "profiles: read own" on public.profiles;
create policy "profiles: read own" on public.profiles
    for select to authenticated
    using (id = (select auth.uid()));

drop policy if exists "profiles: update own" on public.profiles;
create policy "profiles: update own" on public.profiles
    for update to authenticated
    using (id = (select auth.uid()))
    with check (id = (select auth.uid()));

-- Projects: the ones you own. A new project must name YOU as owner.
drop policy if exists "projects: read own" on public.projects;
create policy "projects: read own" on public.projects
    for select to authenticated
    using (owner_id = (select auth.uid()));

drop policy if exists "projects: create own" on public.projects;
create policy "projects: create own" on public.projects
    for insert to authenticated
    with check (owner_id = (select auth.uid()));

drop policy if exists "projects: update own" on public.projects;
create policy "projects: update own" on public.projects
    for update to authenticated
    using (owner_id = (select auth.uid()))
    with check (owner_id = (select auth.uid()));

-- Datasets: those inside your projects. The file must be in YOUR folder.
drop policy if exists "datasets: read in own projects" on public.datasets;
create policy "datasets: read in own projects" on public.datasets
    for select to authenticated
    using (exists (
        select 1 from public.projects p
        where p.id = datasets.project_id
          and p.owner_id = (select auth.uid())
    ));

drop policy if exists "datasets: add to own projects" on public.datasets;
create policy "datasets: add to own projects" on public.datasets
    for insert to authenticated
    with check (
        exists (
            select 1 from public.projects p
            where p.id = datasets.project_id
              and p.owner_id = (select auth.uid())
        )
        and storage_path like (select auth.uid())::text || '/%'
    );

-- Analyses: those inside your projects (checked again after an update).
drop policy if exists "analyses: read in own projects" on public.analyses;
create policy "analyses: read in own projects" on public.analyses
    for select to authenticated
    using (exists (
        select 1 from public.projects p
        where p.id = analyses.project_id
          and p.owner_id = (select auth.uid())
    ));

drop policy if exists "analyses: add to own projects" on public.analyses;
create policy "analyses: add to own projects" on public.analyses
    for insert to authenticated
    with check (exists (
        select 1 from public.projects p
        where p.id = analyses.project_id
          and p.owner_id = (select auth.uid())
    ));

drop policy if exists "analyses: update in own projects" on public.analyses;
create policy "analyses: update in own projects" on public.analyses
    for update to authenticated
    using (exists (
        select 1 from public.projects p
        where p.id = analyses.project_id
          and p.owner_id = (select auth.uid())
    ))
    with check (exists (
        select 1 from public.projects p
        where p.id = analyses.project_id
          and p.owner_id = (select auth.uid())
    ));

-- Reports: report -> analysis -> project -> you.
drop policy if exists "reports: read own" on public.reports;
create policy "reports: read own" on public.reports
    for select to authenticated
    using (exists (
        select 1 from public.analyses a
        join public.projects p on p.id = a.project_id
        where a.id = reports.analysis_id
          and p.owner_id = (select auth.uid())
    ));

drop policy if exists "reports: add to own analyses" on public.reports;
create policy "reports: add to own analyses" on public.reports
    for insert to authenticated
    with check (exists (
        select 1 from public.analyses a
        join public.projects p on p.id = a.project_id
        where a.id = reports.analysis_id
          and p.owner_id = (select auth.uid())
    ));

drop policy if exists "reports: update own" on public.reports;
create policy "reports: update own" on public.reports
    for update to authenticated
    using (exists (
        select 1 from public.analyses a
        join public.projects p on p.id = a.project_id
        where a.id = reports.analysis_id
          and p.owner_id = (select auth.uid())
    ))
    with check (
        exists (
            select 1 from public.analyses a
            join public.projects p on p.id = a.project_id
            where a.id = reports.analysis_id
              and p.owner_id = (select auth.uid())
        )
        and (storage_path is null
             or storage_path like (select auth.uid())::text || '/%')
    );

-- ---------------------------------------------------------------------------
-- 9. Private storage buckets. public = false: no file can be fetched by a
--    plain link. Downloads need the owner's token or a short-lived signed URL.
--    Every object lives under a folder named after its owner's user id:
--      datasets:  <user-id>/<project-id>/<dataset-id>.csv
--      artifacts: <user-id>/<project-id>/<analysis-id>/charts/<chart-id>.png
--                 <user-id>/<project-id>/<analysis-id>/reports/<report-id>.pdf
-- ---------------------------------------------------------------------------
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values
    ('datasets', 'datasets', false, 5242880, array[
        'text/csv',
        'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    ]),
    -- Charts are stored as PNG and reports as PDF. Nothing else is accepted.
    ('artifacts', 'artifacts', false, 20971520, array[
        'application/pdf', 'image/png'
    ])
on conflict (id) do update
    set public = false,
        file_size_limit = excluded.file_size_limit,
        allowed_mime_types = excluded.allowed_mime_types;

-- Storage objects need their OWN policies: protecting the tables above does
-- not protect the files. You may read, add and remove only files in your folder.
drop policy if exists "zanyra files: read own folder" on storage.objects;
create policy "zanyra files: read own folder" on storage.objects
    for select to authenticated
    using (
        bucket_id in ('datasets', 'artifacts')
        and (storage.foldername(name))[1] = (select auth.uid())::text
    );

drop policy if exists "zanyra files: add to own folder" on storage.objects;
create policy "zanyra files: add to own folder" on storage.objects
    for insert to authenticated
    with check (
        bucket_id in ('datasets', 'artifacts')
        and (storage.foldername(name))[1] = (select auth.uid())::text
    );

drop policy if exists "zanyra files: remove from own folder" on storage.objects;
create policy "zanyra files: remove from own folder" on storage.objects
    for delete to authenticated
    using (
        bucket_id in ('datasets', 'artifacts')
        and (storage.foldername(name))[1] = (select auth.uid())::text
    );
