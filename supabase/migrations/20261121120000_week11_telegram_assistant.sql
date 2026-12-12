-- ZANYRA Mini, Week 11: Telegram Analytics Assistant.
--
-- Run AFTER the Week 10 migration (20261115120000_week10_application_memory.sql).
-- How to apply: Supabase dashboard -> SQL Editor -> New query -> paste this
-- whole file -> Run. It is safe to run again: every statement checks first.
--
-- What it adds:
--   1. A "source" on datasets, analyses and reports: 'web' or 'telegram'.
--      Telegram work is saved in the SAME tables as web work, so the
--      dashboard shows it. There is no second, hidden data store.
--   2. telegram_events: the activity log the dashboard's Telegram page shows
--      (account linked, file received, analysis finished, PDF sent, ...).
--   3. telegram_deliveries: one row per attempt to send a report PDF into
--      Telegram, with its own status. A failed send never changes the
--      analysis or the report.
--
-- Not stored here: the Telegram link itself and its sign-in session. Those
-- stay in the backend's private local database (backend/storage/zanyra.db),
-- because they are credentials, not application records.

-- ---------------------------------------------------------------------------
-- 1. Where each record came from. Set when the row is created; users cannot
--    change it afterwards (it is not in any UPDATE grant).
-- ---------------------------------------------------------------------------
alter table public.datasets
    add column if not exists source text not null default 'web';
alter table public.analyses
    add column if not exists source text not null default 'web';
alter table public.reports
    add column if not exists source text not null default 'web';

do $$
begin
    if not exists (select 1 from pg_constraint where conname = 'datasets_source_check') then
        alter table public.datasets add constraint datasets_source_check
            check (source in ('web', 'telegram'));
    end if;
    if not exists (select 1 from pg_constraint where conname = 'analyses_source_check') then
        alter table public.analyses add constraint analyses_source_check
            check (source in ('web', 'telegram'));
    end if;
    if not exists (select 1 from pg_constraint where conname = 'reports_source_check') then
        alter table public.reports add constraint reports_source_check
            check (source in ('web', 'telegram'));
    end if;
    -- Lets a delivery point at (report, analysis) together; see section 3.
    if not exists (select 1 from pg_constraint where conname = 'reports_id_analysis_key') then
        alter table public.reports add constraint reports_id_analysis_key
            unique (id, analysis_id);
    end if;
end;
$$;

-- ---------------------------------------------------------------------------
-- 2. telegram_events: what happened in the Telegram conversation.
--    Append-only: users may read and add their own events, never edit them.
-- ---------------------------------------------------------------------------
create table if not exists public.telegram_events (
    id uuid primary key default gen_random_uuid(),
    owner_id uuid not null default auth.uid(),
    kind text not null check (kind in (
        'linked', 'unlinked',
        'message_in', 'message_out',
        'project_selected',
        'dataset_received', 'dataset_rejected',
        'analysis_completed', 'analysis_needs_clarification', 'analysis_failed',
        'report_ready', 'report_failed',
        'report_sent', 'report_send_failed', 'report_send_unknown'
    )),
    -- Short, human-readable. Never a whole dataset or a token.
    text text not null default '' check (char_length(text) <= 1000),
    project_id uuid,
    dataset_id uuid,
    analysis_id uuid,
    report_id uuid,
    -- The Telegram message id, when the event belongs to one.
    telegram_message_id bigint,
    -- Same inbound event twice (a retried delivery) = saved once.
    event_key text check (char_length(event_key) <= 200),
    created_at timestamptz not null default now(),
    constraint telegram_events_owner_fk foreign key (owner_id)
        references auth.users (id) on delete cascade,
    constraint telegram_events_project_fk foreign key (project_id)
        references public.projects (id) on delete set null,
    constraint telegram_events_dataset_fk foreign key (dataset_id)
        references public.datasets (id) on delete set null,
    constraint telegram_events_analysis_fk foreign key (analysis_id)
        references public.analyses (id) on delete set null,
    constraint telegram_events_report_fk foreign key (report_id)
        references public.reports (id) on delete set null,
    constraint telegram_events_key unique (owner_id, event_key)
);

create index if not exists telegram_events_owner_created_idx
    on public.telegram_events (owner_id, created_at desc);

-- ---------------------------------------------------------------------------
-- 3. telegram_deliveries: sending one report PDF into Telegram.
--    pending -> sending -> sent | failed | unknown
--    "unknown" = the network timed out after the file left: it MAY have
--    arrived. It is never retried automatically (no silent duplicates).
-- ---------------------------------------------------------------------------
create table if not exists public.telegram_deliveries (
    id uuid primary key default gen_random_uuid(),
    report_id uuid not null,
    analysis_id uuid not null,
    -- Made from the Telegram message that asked for it. The same request
    -- twice finds this row instead of sending the PDF again.
    request_key uuid not null,
    -- The private chat the PDF goes to. Chosen by the server from the
    -- linked account, never from text the AI wrote.
    telegram_chat_id bigint not null,
    status text not null default 'pending'
        check (status in ('pending', 'sending', 'sent', 'failed', 'unknown')),
    attempts integer not null default 0 check (attempts between 0 and 10),
    -- Telegram's id for the sent message. "sent" means Telegram accepted
    -- it, not that a person has read it.
    telegram_message_id bigint,
    error_message text check (char_length(error_message) <= 500),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    sent_at timestamptz,
    constraint telegram_deliveries_report_fk foreign key (report_id, analysis_id)
        references public.reports (id, analysis_id) on delete cascade,
    constraint telegram_deliveries_request_key unique (report_id, request_key),
    constraint telegram_deliveries_sent_has_message check (
        status <> 'sent' or telegram_message_id is not null
    )
);

create index if not exists telegram_deliveries_analysis_idx
    on public.telegram_deliveries (analysis_id, created_at desc);

-- ---------------------------------------------------------------------------
-- 4. Grants: signed-out visitors get nothing. Events cannot be edited.
--    A delivery may only change its progress columns.
-- ---------------------------------------------------------------------------
revoke all on public.telegram_events, public.telegram_deliveries from anon;
revoke all on public.telegram_events, public.telegram_deliveries from authenticated;

grant select, insert on public.telegram_events to authenticated;

grant select, insert on public.telegram_deliveries to authenticated;
grant update (status, attempts, telegram_message_id, error_message, updated_at, sent_at)
    on public.telegram_deliveries to authenticated;

-- ---------------------------------------------------------------------------
-- 5. Row Level Security: your own events and deliveries only. An event may
--    only point at records that are yours, so it cannot be used to probe
--    whether another user's id exists.
-- ---------------------------------------------------------------------------
alter table public.telegram_events enable row level security;
alter table public.telegram_deliveries enable row level security;

drop policy if exists "telegram events: read own" on public.telegram_events;
create policy "telegram events: read own" on public.telegram_events
    for select to authenticated
    using (owner_id = (select auth.uid()));

drop policy if exists "telegram events: add own" on public.telegram_events;
create policy "telegram events: add own" on public.telegram_events
    for insert to authenticated
    with check (
        owner_id = (select auth.uid())
        and (project_id is null or exists (
            select 1 from public.projects p
            where p.id = telegram_events.project_id
              and p.owner_id = (select auth.uid())))
        and (dataset_id is null or exists (
            select 1 from public.datasets d
            join public.projects p on p.id = d.project_id
            where d.id = telegram_events.dataset_id
              and p.owner_id = (select auth.uid())))
        and (analysis_id is null or exists (
            select 1 from public.analyses a
            join public.projects p on p.id = a.project_id
            where a.id = telegram_events.analysis_id
              and p.owner_id = (select auth.uid())))
        and (report_id is null or exists (
            select 1 from public.reports r
            join public.analyses a on a.id = r.analysis_id
            join public.projects p on p.id = a.project_id
            where r.id = telegram_events.report_id
              and p.owner_id = (select auth.uid())))
    );

drop policy if exists "telegram deliveries: read own" on public.telegram_deliveries;
create policy "telegram deliveries: read own" on public.telegram_deliveries
    for select to authenticated
    using (exists (
        select 1 from public.analyses a
        join public.projects p on p.id = a.project_id
        where a.id = telegram_deliveries.analysis_id
          and p.owner_id = (select auth.uid())
    ));

drop policy if exists "telegram deliveries: add own" on public.telegram_deliveries;
create policy "telegram deliveries: add own" on public.telegram_deliveries
    for insert to authenticated
    with check (exists (
        select 1 from public.analyses a
        join public.projects p on p.id = a.project_id
        where a.id = telegram_deliveries.analysis_id
          and p.owner_id = (select auth.uid())
    ));

drop policy if exists "telegram deliveries: update own" on public.telegram_deliveries;
create policy "telegram deliveries: update own" on public.telegram_deliveries
    for update to authenticated
    using (exists (
        select 1 from public.analyses a
        join public.projects p on p.id = a.project_id
        where a.id = telegram_deliveries.analysis_id
          and p.owner_id = (select auth.uid())
    ))
    with check (exists (
        select 1 from public.analyses a
        join public.projects p on p.id = a.project_id
        where a.id = telegram_deliveries.analysis_id
          and p.owner_id = (select auth.uid())
    ));
