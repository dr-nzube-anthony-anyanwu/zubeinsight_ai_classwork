-- Week 12 access-control and integrity checks. Runs AFTER rls_check.sql (it
-- reuses Account A's project 1111...0001 and dataset 2222...0001).
\set ON_ERROR_STOP on
\o /dev/null

-- ---------------------------------------------------------------- Account A
set role authenticated;
select set_config('request.jwt.claim.sub', 'aaaaaaaa-0000-4000-8000-000000000001', false);

insert into public.automation_schedules (id, project_id, name, drive_file_id, analysis_config, enabled, next_run_at)
values ('66666666-0000-4000-8000-000000000001', '11111111-0000-4000-8000-000000000001',
        'Demo Clinic Daily Analytics', '1ZanyraTeachingCsvFileId_abc123', '{"value_column": "amount_ngn"}',
        true, '2026-11-29T08:00:00Z');
\echo 'ok  A creates a schedule in their own project (owner_id from the token)'

insert into public.automation_runs (id, schedule_id, trigger, scheduled_for, report_period, period_label, time_zone)
values ('77777777-0000-4000-8000-000000000001', '66666666-0000-4000-8000-000000000001', 'scheduled',
        '2026-11-29T08:00:00Z', 'full_dataset', 'Full dataset', 'Africa/Lagos');
\echo 'ok  A adds a run for one planned occurrence'

do $$ declare refused boolean := false; begin
    begin
        insert into public.automation_runs (schedule_id, trigger, scheduled_for, report_period, period_label, time_zone)
        values ('66666666-0000-4000-8000-000000000001', 'scheduled', '2026-11-29T09:00:00+01:00',
                'full_dataset', 'Full dataset', 'Africa/Lagos');
    exception when unique_violation then refused := true; end;
    if not refused then raise exception 'FAIL: the same occurrence (written in another time zone) got a second run'; end if;
end $$;
\echo 'ok  the same occurrence cannot get a second run, even written as 09:00+01:00'

do $$ declare refused boolean := false; begin
    begin
        insert into public.automation_runs (schedule_id, trigger, report_period, period_label, time_zone)
        values ('66666666-0000-4000-8000-000000000001', 'manual', 'full_dataset', 'Full dataset', 'Africa/Lagos');
    exception when check_violation then refused := true; end;
    if not refused then raise exception 'FAIL: a manual run without a request_key was accepted'; end if;
end $$;
\echo 'ok  a manual run needs its request_key; a scheduled run needs its planned time'

do $$ declare refused boolean := false; begin
    begin
        insert into public.automation_schedules (project_id, name, drive_file_id, analysis_config, enabled)
        values ('11111111-0000-4000-8000-000000000001', 'No clock', '1ZanyraTeachingCsvFileId_abc123', '{}', true);
    exception when check_violation then refused := true; end;
    if not refused then raise exception 'FAIL: an enabled schedule without a next run time was accepted'; end if;
end $$;
\echo 'ok  an enabled schedule must have a next run time'

do $$ declare refused boolean := false; begin
    begin
        insert into public.automation_schedules (project_id, name, drive_file_id, analysis_config, report_period)
        values ('11111111-0000-4000-8000-000000000001', 'No date', '1ZanyraTeachingCsvFileId_abc123', '{}', 'specific_day');
    exception when check_violation then refused := true; end;
    if not refused then raise exception 'FAIL: a chosen-day schedule without a date was accepted'; end if;
end $$;
\echo 'ok  a chosen-day schedule must say which day'

-- The claim: two workers run the same conditional update; only one row changes.
do $$ declare first_count int; second_count int; begin
    update public.automation_runs set status = 'running', claimed_by = 'worker-1', attempts = 1
        where id = '77777777-0000-4000-8000-000000000001' and status = 'queued' and attempts = 0;
    get diagnostics first_count = row_count;
    update public.automation_runs set status = 'running', claimed_by = 'worker-2', attempts = 1
        where id = '77777777-0000-4000-8000-000000000001' and status = 'queued' and attempts = 0;
    get diagnostics second_count = row_count;
    if first_count <> 1 or second_count <> 0 then
        raise exception 'FAIL: claims changed % and % rows', first_count, second_count;
    end if;
end $$;
\echo 'ok  of two claims on the same run, exactly one succeeds'

do $$ declare refused boolean := false; begin
    begin
        update public.automation_runs set scheduled_for = '2026-12-01T08:00:00Z'
            where id = '77777777-0000-4000-8000-000000000001';
    exception when insufficient_privilege then refused := true; end;
    if not refused then raise exception 'FAIL: a run was moved to another occurrence'; end if;
end $$;
\echo 'ok  a run cannot be moved to another occurrence or schedule'

insert into public.datasets (id, project_id, filename, size_bytes, sha256, storage_path, profile, source) values
    ('22222222-0000-4000-8000-000000000012', '11111111-0000-4000-8000-000000000001',
     'clinic_daily_visits.csv', 300, repeat('c', 64),
     'aaaaaaaa-0000-4000-8000-000000000001/11111111-0000-4000-8000-000000000001/22222222-0000-4000-8000-000000000012.csv',
     '{"rows": 8}', 'automation');
\echo 'ok  a dataset can be marked source = automation'

do $$ declare refused boolean := false; begin
    begin
        insert into public.datasets (id, project_id, filename, size_bytes, sha256, storage_path, profile, source)
        values (gen_random_uuid(), '11111111-0000-4000-8000-000000000001', 'x.csv', 1, repeat('d', 64),
                'aaaaaaaa-0000-4000-8000-000000000001/x.csv', '{}', 'robot');
    exception when check_violation then refused := true; end;
    if not refused then raise exception 'FAIL: an unknown source was accepted'; end if;
end $$;
\echo 'ok  only web, telegram and automation are valid sources'

-- ---------------------------------------------------------------- Account B
select set_config('request.jwt.claim.sub', 'bbbbbbbb-0000-4000-8000-000000000002', false);

do $$ begin
    if exists (select 1 from public.automation_schedules) or exists (select 1 from public.automation_runs) then
        raise exception 'FAIL: B can see A''s schedules or runs';
    end if;
end $$;
\echo 'ok  B sees none of A''s schedules or runs'

do $$ declare changed int; begin
    update public.automation_schedules set enabled = false, next_run_at = null
        where id = '66666666-0000-4000-8000-000000000001';
    get diagnostics changed = row_count;
    if changed <> 0 then raise exception 'FAIL: B paused A''s schedule'; end if;
    delete from public.automation_schedules where id = '66666666-0000-4000-8000-000000000001';
    get diagnostics changed = row_count;
    if changed <> 0 then raise exception 'FAIL: B deleted A''s schedule'; end if;
end $$;
\echo 'ok  B cannot pause or delete A''s schedule'

do $$ declare refused boolean := false; begin
    begin
        insert into public.automation_schedules (project_id, name, drive_file_id, analysis_config)
        values ('11111111-0000-4000-8000-000000000001', 'Sneaky', '1ZanyraTeachingCsvFileId_abc123', '{}');
    exception when insufficient_privilege then refused := true; end;
    if not refused then raise exception 'FAIL: B made a schedule in A''s project'; end if;
end $$;
\echo 'ok  B cannot make a schedule in A''s project'

do $$ declare refused boolean := false; begin
    begin
        insert into public.automation_runs (schedule_id, trigger, request_key, report_period, period_label, time_zone)
        values ('66666666-0000-4000-8000-000000000001', 'manual', gen_random_uuid(), 'full_dataset', 'x', 'Africa/Lagos');
    exception when insufficient_privilege or foreign_key_violation then refused := true; end;
    if not refused then raise exception 'FAIL: B added a run to A''s schedule'; end if;
end $$;
\echo 'ok  B cannot add a run to A''s schedule'

-- B's own schedule may not point a run at A's dataset.
insert into public.projects (id, name) values ('11111111-0000-4000-8000-000000000003', 'B project');
insert into public.automation_schedules (id, project_id, name, drive_file_id, analysis_config)
values ('66666666-0000-4000-8000-000000000002', '11111111-0000-4000-8000-000000000003', 'B schedule',
        '1ZanyraTeachingCsvFileId_abc123', '{}');
insert into public.automation_runs (id, schedule_id, trigger, request_key, report_period, period_label, time_zone)
values ('77777777-0000-4000-8000-000000000002', '66666666-0000-4000-8000-000000000002', 'manual',
        gen_random_uuid(), 'full_dataset', 'x', 'Africa/Lagos');
do $$ declare refused boolean := false; begin
    begin
        update public.automation_runs set dataset_id = '22222222-0000-4000-8000-000000000012'
            where id = '77777777-0000-4000-8000-000000000002';
    exception when insufficient_privilege then refused := true; end;
    if not refused then raise exception 'FAIL: B''s run points at A''s dataset'; end if;
end $$;
\echo 'ok  B''s run cannot point at A''s dataset'

-- ---------------------------------------------------------------- Signed out
reset role;
set role anon;
do $$ declare refused boolean := false; begin
    begin
        perform 1 from public.automation_schedules;
    exception when insufficient_privilege then refused := true; end;
    if not refused then raise exception 'FAIL: a signed-out visitor could read schedules'; end if;
end $$;
\echo 'ok  a signed-out visitor cannot read schedules'
reset role;
\echo 'ALL WEEK 12 ACCESS CHECKS PASSED'
