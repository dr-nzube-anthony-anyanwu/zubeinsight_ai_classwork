-- ZANYRA Mini, Week 12: Autonomous Analytics Workflows.
--
-- Run AFTER the Week 10 and Week 11 migrations (oldest first).
-- How to apply: Supabase dashboard -> SQL Editor -> New query -> paste this
-- whole file -> Run. It is safe to run again: every statement checks first.
--
-- What it adds:
--   1. 'automation' as a third "source" for datasets, analyses and reports,
--      so work done by the 9 AM schedule shows on the dashboard with its own
--      badge. Still ONE set of tables for all work: no hidden second store.
--   2. automation_schedules: the saved instructions ("every day at 09:00
--      Africa/Lagos, fetch this Google Drive CSV, analyse it, send it").
--   3. automation_runs: the register of every attempt, scheduled or manual,
--      with its own progress, result and delivery status.
--
-- The rules that stop a daily report being made twice live HERE, in the
-- database, not in Python:
--   * unique (schedule_id, scheduled_for): one row per planned occurrence,
--     however many scheduler programs are running.
--   * unique (schedule_id, request_key): one row per "Run now" click.
--
-- Not stored here: the Google sign-in (token) and the Telegram link. Both are
-- credentials and stay in private files on the teacher's computer.

-- ---------------------------------------------------------------------------
-- 1. 'automation' as a source. The Week 11 checks are replaced by wider ones.
-- ---------------------------------------------------------------------------
alter table public.datasets drop constraint if exists datasets_source_check;
alter table public.datasets add constraint datasets_source_check
    check (source in ('web', 'telegram', 'automation'));
alter table public.analyses drop constraint if exists analyses_source_check;
alter table public.analyses add constraint analyses_source_check
    check (source in ('web', 'telegram', 'automation'));
alter table public.reports drop constraint if exists reports_source_check;
alter table public.reports add constraint reports_source_check
    check (source in ('web', 'telegram', 'automation'));

-- ---------------------------------------------------------------------------
-- 2. automation_schedules: WHAT to do and WHEN.
-- ---------------------------------------------------------------------------
create table if not exists public.automation_schedules (
    id uuid primary key default gen_random_uuid(),
    owner_id uuid not null default auth.uid(),
    project_id uuid not null,
    name text not null check (char_length(btrim(name)) between 1 and 100),
    -- The dataset source. Only one kind in Week 12.
    source_kind text not null default 'google_drive_csv'
        check (source_kind = 'google_drive_csv'),
    -- Google Drive's id for ONE file, recorded by the bootstrap helper.
    -- Never a file found by searching for a name.
    drive_file_id text not null check (drive_file_id ~ '^[A-Za-z0-9_-]{10,200}$'),
    drive_file_name text check (char_length(drive_file_name) <= 200),
    -- The columns, currency and duplicate choice, exactly as a web analysis.
    analysis_config jsonb not null,
    -- Which rows to analyse (separate from WHEN to run):
    --   full_dataset   every row in the file
    --   previous_day   the local calendar day before the run
    --   specific_day   one chosen local date (period_date), for class demos
    report_period text not null default 'full_dataset'
        check (report_period in ('full_dataset', 'previous_day', 'specific_day')),
    period_date date,
    -- Wall-clock time and IANA time zone, e.g. 09:00 + Africa/Lagos.
    local_time time not null default '09:00',
    time_zone text not null default 'Africa/Lagos'
        check (char_length(time_zone) between 1 and 64),
    -- Write the PDF's words with AI (falls back to the template if it fails).
    use_ai boolean not null default false,
    enabled boolean not null default false,
    -- The next planned occurrence as a UTC instant. Null while paused.
    next_run_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint automation_schedules_owner_fk foreign key (owner_id)
        references auth.users (id) on delete cascade,
    constraint automation_schedules_project_fk foreign key (project_id)
        references public.projects (id) on delete cascade,
    constraint automation_schedules_period_date check (
        (report_period = 'specific_day') = (period_date is not null)
    ),
    constraint automation_schedules_enabled_has_next check (
        not enabled or next_run_at is not null
    ),
    -- Lets runs point at (schedule, owner) together; see below.
    constraint automation_schedules_id_owner_key unique (id, owner_id)
);

create index if not exists automation_schedules_owner_idx
    on public.automation_schedules (owner_id, created_at desc);
create index if not exists automation_schedules_due_idx
    on public.automation_schedules (next_run_at) where enabled;

drop trigger if exists automation_schedules_touch_updated_at on public.automation_schedules;
create trigger automation_schedules_touch_updated_at
    before update on public.automation_schedules
    for each row execute function public.touch_updated_at();

-- ---------------------------------------------------------------------------
-- 3. automation_runs: one row per attempt to do the work.
--    status:          queued -> running -> succeeded | no_data | failed
--                     skipped = a missed occurrence that was not run
--    delivery_status: pending -> sending -> sent | failed | uncertain
--                     not_needed = nothing to send (e.g. skipped)
-- ---------------------------------------------------------------------------
create table if not exists public.automation_runs (
    id uuid primary key default gen_random_uuid(),
    schedule_id uuid not null,
    owner_id uuid not null default auth.uid(),
    trigger text not null check (trigger in ('scheduled', 'manual')),
    -- The planned occurrence (scheduled runs). Manual runs have none, so they
    -- never use up the next daily run.
    scheduled_for timestamptz,
    -- Made by the browser for each "Run now" click (manual runs).
    request_key uuid,
    status text not null default 'queued'
        check (status in ('queued', 'running', 'succeeded', 'no_data', 'failed', 'skipped')),
    -- The last step reached: retrieve, analyse, report, notify, done.
    stage text not null default 'queued' check (char_length(stage) <= 20),
    -- The reporting period, FROZEN when the row is created, so a retry
    -- tomorrow still analyses the same day. Start inclusive, end exclusive.
    report_period text not null
        check (report_period in ('full_dataset', 'previous_day', 'specific_day')),
    period_start timestamptz,
    period_end timestamptz,
    period_label text not null check (char_length(period_label) <= 100),
    time_zone text not null check (char_length(time_zone) <= 64),
    -- What was fetched from Google Drive (never the token).
    source jsonb not null default '{}'::jsonb,
    rows_in_source integer check (rows_in_source >= 0),
    rows_in_period integer check (rows_in_period >= 0),
    dataset_id uuid,
    analysis_id uuid,
    report_id uuid,
    -- The numbers shown on the page, copied from the SAVED analysis.
    summary jsonb,
    delivery_status text not null default 'pending'
        check (delivery_status in ('pending', 'sending', 'sent', 'failed', 'uncertain', 'not_needed')),
    -- Per message: {"summary": {...}, "pdf": {...}} with status and Telegram ids.
    delivery jsonb not null default '{}'::jsonb,
    -- Crash recovery: who is working on it, and until when that claim holds.
    claimed_by text check (char_length(claimed_by) <= 100),
    lease_expires_at timestamptz,
    attempts integer not null default 0 check (attempts between 0 and 20),
    error_message text check (char_length(error_message) <= 500),
    created_at timestamptz not null default now(),
    started_at timestamptz,
    finished_at timestamptz,
    updated_at timestamptz not null default now(),
    constraint automation_runs_schedule_fk foreign key (schedule_id, owner_id)
        references public.automation_schedules (id, owner_id) on delete cascade,
    constraint automation_runs_dataset_fk foreign key (dataset_id)
        references public.datasets (id) on delete set null,
    constraint automation_runs_analysis_fk foreign key (analysis_id)
        references public.analyses (id) on delete set null,
    constraint automation_runs_report_fk foreign key (report_id)
        references public.reports (id) on delete set null,
    -- THE duplicate guard: one row per planned occurrence of a schedule.
    constraint automation_runs_occurrence_key unique (schedule_id, scheduled_for),
    constraint automation_runs_request_key unique (schedule_id, request_key),
    constraint automation_runs_trigger_fields check (
        (trigger = 'scheduled' and scheduled_for is not null and request_key is null)
        or (trigger = 'manual' and scheduled_for is null and request_key is not null)
    ),
    constraint automation_runs_failed_has_reason check (
        status not in ('failed', 'skipped') or error_message is not null
    ),
    constraint automation_runs_period_order check (
        period_start is null or period_end is null or period_start < period_end
    )
);

create index if not exists automation_runs_schedule_created_idx
    on public.automation_runs (schedule_id, created_at desc);
create index if not exists automation_runs_open_idx
    on public.automation_runs (owner_id, status) where status in ('queued', 'running');

-- ---------------------------------------------------------------------------
-- 4. Grants. Signed-out visitors get nothing. Users may change only the
--    listed columns, so an update can never move a schedule to another
--    owner or change which occurrence a run belongs to.
-- ---------------------------------------------------------------------------
revoke all on public.automation_schedules, public.automation_runs from anon;
revoke all on public.automation_schedules, public.automation_runs from authenticated;

grant select, insert, delete on public.automation_schedules to authenticated;
grant update (name, analysis_config, report_period, period_date, local_time, time_zone,
    use_ai, enabled, next_run_at)
    on public.automation_schedules to authenticated;

grant select, insert on public.automation_runs to authenticated;
grant update (status, stage, source, rows_in_source, rows_in_period, dataset_id, analysis_id,
    report_id, summary, delivery_status, delivery, claimed_by, lease_expires_at, attempts,
    error_message, started_at, finished_at, updated_at)
    on public.automation_runs to authenticated;

-- ---------------------------------------------------------------------------
-- 5. Row Level Security: your own schedules and runs only. A schedule may
--    only use your own project; a run may only point at your own records.
-- ---------------------------------------------------------------------------
alter table public.automation_schedules enable row level security;
alter table public.automation_runs enable row level security;

drop policy if exists "automation schedules: read own" on public.automation_schedules;
create policy "automation schedules: read own" on public.automation_schedules
    for select to authenticated
    using (owner_id = (select auth.uid()));

drop policy if exists "automation schedules: create own" on public.automation_schedules;
create policy "automation schedules: create own" on public.automation_schedules
    for insert to authenticated
    with check (
        owner_id = (select auth.uid())
        and exists (select 1 from public.projects p
                    where p.id = automation_schedules.project_id
                      and p.owner_id = (select auth.uid()))
    );

drop policy if exists "automation schedules: update own" on public.automation_schedules;
create policy "automation schedules: update own" on public.automation_schedules
    for update to authenticated
    using (owner_id = (select auth.uid()))
    with check (owner_id = (select auth.uid()));

drop policy if exists "automation schedules: delete own" on public.automation_schedules;
create policy "automation schedules: delete own" on public.automation_schedules
    for delete to authenticated
    using (owner_id = (select auth.uid()));

drop policy if exists "automation runs: read own" on public.automation_runs;
create policy "automation runs: read own" on public.automation_runs
    for select to authenticated
    using (owner_id = (select auth.uid()));

-- Shared by the insert and update policies: every record a run points at
-- must belong to the same user.
drop policy if exists "automation runs: add own" on public.automation_runs;
create policy "automation runs: add own" on public.automation_runs
    for insert to authenticated
    with check (
        owner_id = (select auth.uid())
        and exists (select 1 from public.automation_schedules s
                    where s.id = automation_runs.schedule_id
                      and s.owner_id = (select auth.uid()))
    );

drop policy if exists "automation runs: update own" on public.automation_runs;
create policy "automation runs: update own" on public.automation_runs
    for update to authenticated
    using (owner_id = (select auth.uid()))
    with check (
        owner_id = (select auth.uid())
        and (dataset_id is null or exists (
            select 1 from public.datasets d
            join public.projects p on p.id = d.project_id
            where d.id = automation_runs.dataset_id
              and p.owner_id = (select auth.uid())))
        and (analysis_id is null or exists (
            select 1 from public.analyses a
            join public.projects p on p.id = a.project_id
            where a.id = automation_runs.analysis_id
              and p.owner_id = (select auth.uid())))
        and (report_id is null or exists (
            select 1 from public.reports r
            join public.analyses a on a.id = r.analysis_id
            join public.projects p on p.id = a.project_id
            where r.id = automation_runs.report_id
              and p.owner_id = (select auth.uid())))
    );
