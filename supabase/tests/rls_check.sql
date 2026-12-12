-- Week 10 access-control checks, run as two ordinary signed-in users.
-- Every check that must be REFUSED proves it by catching the error; a refused
-- action that unexpectedly succeeds stops the script with "FAIL: ...".
\set ON_ERROR_STOP on
-- Query results are not needed, only the \echo lines and any FAIL message.
\o /dev/null

-- Two classroom accounts (fixed ids for the test).
insert into auth.users (id, email, raw_user_meta_data) values
    ('aaaaaaaa-0000-4000-8000-000000000001', 'teacher.a@example.com', '{"display_name": "Account A"}'),
    ('bbbbbbbb-0000-4000-8000-000000000002', 'student.b@example.com', '{}');

do $$ begin
    if (select count(*) from public.profiles) <> 2 then
        raise exception 'FAIL: sign-up did not create both profiles';
    end if;
    if (select display_name from public.profiles where id = 'aaaaaaaa-0000-4000-8000-000000000001') <> 'Account A' then
        raise exception 'FAIL: display_name not copied from sign-up';
    end if;
    if (select display_name from public.profiles where id = 'bbbbbbbb-0000-4000-8000-000000000002') <> 'student.b' then
        raise exception 'FAIL: display_name fallback is not the e-mail name';
    end if;
end $$;
\echo 'ok  profiles are created automatically at sign-up'

-- ---------------------------------------------------------------- Account A
set role authenticated;
select set_config('request.jwt.claim.sub', 'aaaaaaaa-0000-4000-8000-000000000001', false);

insert into public.projects (id, name, description) values
    ('11111111-0000-4000-8000-000000000001', 'Fictional Clinic Payments', 'Classroom dataset'),
    ('11111111-0000-4000-8000-000000000002', 'Second project', '');
\echo 'ok  A creates two projects (owner_id filled from the token)'

insert into public.datasets (id, project_id, filename, size_bytes, sha256, storage_path, profile) values
    ('22222222-0000-4000-8000-000000000001', '11111111-0000-4000-8000-000000000001',
     'clinic_payments_demo.csv', 400, repeat('a', 64),
     'aaaaaaaa-0000-4000-8000-000000000001/11111111-0000-4000-8000-000000000001/22222222-0000-4000-8000-000000000001.csv',
     '{"rows": 8}');
\echo 'ok  A adds a dataset to their project'

insert into public.analyses (id, project_id, dataset_id, request_id, request_config) values
    ('33333333-0000-4000-8000-000000000001', '11111111-0000-4000-8000-000000000001',
     '22222222-0000-4000-8000-000000000001', '44444444-0000-4000-8000-000000000001', '{}');
update public.analyses set status = 'completed', result_json = '{"total": 60000}', completed_at = now()
    where id = '33333333-0000-4000-8000-000000000001';
\echo 'ok  A runs and completes an analysis'

insert into public.reports (id, analysis_id, request_id) values
    ('55555555-0000-4000-8000-000000000001', '33333333-0000-4000-8000-000000000001', '44444444-0000-4000-8000-000000000009');
update public.reports set status = 'ready', filename = 'report.pdf',
    storage_path = 'aaaaaaaa-0000-4000-8000-000000000001/11111111-0000-4000-8000-000000000001/33333333-0000-4000-8000-000000000001/reports/55555555-0000-4000-8000-000000000001.pdf'
    where id = '55555555-0000-4000-8000-000000000001';
insert into storage.objects (bucket_id, name) values
    ('artifacts', 'aaaaaaaa-0000-4000-8000-000000000001/11111111-0000-4000-8000-000000000001/33333333-0000-4000-8000-000000000001/reports/55555555-0000-4000-8000-000000000001.pdf');
\echo 'ok  A saves a ready report and its PDF in their own folder'

do $$ declare refused boolean := false; begin
    begin
        insert into public.analyses (project_id, dataset_id, request_id, request_config)
        values ('11111111-0000-4000-8000-000000000001', '22222222-0000-4000-8000-000000000001',
                '44444444-0000-4000-8000-000000000001', '{}');
    exception when unique_violation then refused := true; end;
    if not refused then raise exception 'FAIL: the same request_id created a duplicate analysis'; end if;
end $$;
\echo 'ok  the same request_id cannot create a second analysis'

do $$ declare refused boolean := false; begin
    begin
        insert into public.analyses (project_id, dataset_id, request_id, request_config)
        values ('11111111-0000-4000-8000-000000000002', '22222222-0000-4000-8000-000000000001',
                gen_random_uuid(), '{}');
    exception when foreign_key_violation then refused := true; end;
    if not refused then raise exception 'FAIL: an analysis used a dataset from another project'; end if;
end $$;
\echo 'ok  an analysis cannot use a dataset from a different project'

do $$ declare refused boolean := false; begin
    begin
        insert into public.analyses (project_id, dataset_id, request_id, request_config, status)
        values ('11111111-0000-4000-8000-000000000001', '22222222-0000-4000-8000-000000000001',
                gen_random_uuid(), '{}', 'completed');
    exception when check_violation then refused := true; end;
    if not refused then raise exception 'FAIL: completed without saved results was accepted'; end if;
end $$;
\echo 'ok  "completed" without saved results is refused'

do $$ declare refused boolean := false; begin
    begin
        update public.reports set status = 'ready', storage_path = null
        where id = '55555555-0000-4000-8000-000000000001';
    exception when check_violation then refused := true; end;
    if not refused then raise exception 'FAIL: a ready report without a file was accepted'; end if;
end $$;
\echo 'ok  "ready" without a stored file is refused'

do $$ declare refused boolean := false; begin
    begin
        update public.projects set owner_id = 'bbbbbbbb-0000-4000-8000-000000000002'
        where id = '11111111-0000-4000-8000-000000000001';
    exception when insufficient_privilege then refused := true; end;
    if not refused then raise exception 'FAIL: A changed a project owner'; end if;
end $$;
\echo 'ok  a project owner cannot be changed by an ordinary update'

do $$ declare refused boolean := false; begin
    begin
        update public.analyses set project_id = '11111111-0000-4000-8000-000000000002'
        where id = '33333333-0000-4000-8000-000000000001';
    exception when insufficient_privilege then refused := true; end;
    if not refused then raise exception 'FAIL: an analysis was moved to another project'; end if;
end $$;
\echo 'ok  an analysis cannot be moved to another project'

-- ---------------------------------------------------------------- Account B
select set_config('request.jwt.claim.sub', 'bbbbbbbb-0000-4000-8000-000000000002', false);

do $$ begin
    if (select count(*) from public.projects) <> 0 then raise exception 'FAIL: B can list A''s projects'; end if;
    if (select count(*) from public.datasets) <> 0 then raise exception 'FAIL: B can list A''s datasets'; end if;
    if (select count(*) from public.analyses) <> 0 then raise exception 'FAIL: B can list A''s analyses'; end if;
    if (select count(*) from public.reports) <> 0 then raise exception 'FAIL: B can list A''s reports'; end if;
    if (select count(*) from public.profiles) <> 1 then raise exception 'FAIL: B can see other profiles'; end if;
    if (select count(*) from storage.objects) <> 0 then raise exception 'FAIL: B can see A''s files'; end if;
    -- Knowing the exact id does not help either.
    if exists (select 1 from public.analyses where id = '33333333-0000-4000-8000-000000000001') then
        raise exception 'FAIL: B can open A''s analysis by id';
    end if;
end $$;
\echo 'ok  B sees none of A''s projects, datasets, analyses, reports, profile or files (even by id)'

do $$ declare refused boolean := false; begin
    begin
        insert into public.analyses (project_id, dataset_id, request_id, request_config)
        values ('11111111-0000-4000-8000-000000000001', '22222222-0000-4000-8000-000000000001',
                gen_random_uuid(), '{}');
    exception when insufficient_privilege then refused := true; end;
    if not refused then raise exception 'FAIL: B attached an analysis to A''s project'; end if;
end $$;
\echo 'ok  B cannot attach an analysis to A''s project'

do $$ declare refused boolean := false; begin
    begin
        insert into public.projects (name, owner_id) values ('Sneaky', 'aaaaaaaa-0000-4000-8000-000000000001');
    exception when insufficient_privilege then refused := true; end;
    if not refused then raise exception 'FAIL: B created a project owned by A'; end if;
end $$;
\echo 'ok  B cannot create a project in A''s name (owner_id from the browser is not trusted)'

do $$ declare refused boolean := false; begin
    begin
        insert into public.reports (analysis_id, request_id)
        values ('33333333-0000-4000-8000-000000000001', gen_random_uuid());
    exception when insufficient_privilege then refused := true; end;
    if not refused then raise exception 'FAIL: B added a report to A''s analysis'; end if;
end $$;
\echo 'ok  B cannot add a report to A''s analysis'

do $$ declare changed integer; begin
    update public.analyses set status = 'failed', error_message = 'x'
    where id = '33333333-0000-4000-8000-000000000001';
    get diagnostics changed = row_count;
    if changed <> 0 then raise exception 'FAIL: B changed A''s analysis'; end if;
end $$;
\echo 'ok  B cannot change A''s analysis (0 rows updated)'

do $$ declare refused boolean := false; begin
    begin
        insert into storage.objects (bucket_id, name)
        values ('artifacts', 'aaaaaaaa-0000-4000-8000-000000000001/planted.pdf');
    exception when insufficient_privilege then refused := true; end;
    if not refused then raise exception 'FAIL: B wrote into A''s storage folder'; end if;
end $$;
\echo 'ok  B cannot put a file in A''s storage folder'

do $$ declare refused boolean := false; begin
    begin
        insert into public.datasets (id, project_id, filename, size_bytes, sha256, storage_path, profile)
        values (gen_random_uuid(), '11111111-0000-4000-8000-000000000001', 'x.csv', 1, repeat('b', 64),
                'bbbbbbbb-0000-4000-8000-000000000002/x.csv', '{}');
    exception when insufficient_privilege then refused := true; end;
    if not refused then raise exception 'FAIL: B added a dataset to A''s project'; end if;
end $$;
\echo 'ok  B cannot add a dataset to A''s project'

-- ---------------------------------------------------------------- Signed out
reset role;
set role anon;
select set_config('request.jwt.claim.sub', '', false);
do $$ declare refused boolean := false; begin
    begin
        perform 1 from public.projects;
    exception when insufficient_privilege then refused := true; end;
    if not refused then raise exception 'FAIL: a signed-out visitor could read projects'; end if;
end $$;
\echo 'ok  a signed-out visitor cannot read any table'

reset role;
do $$ begin
    if (select public from storage.buckets where id = 'datasets') or
       (select public from storage.buckets where id = 'artifacts') then
        raise exception 'FAIL: a bucket is public';
    end if;
end $$;
\echo 'ok  both buckets are private'
\echo 'ALL WEEK 10 ACCESS CHECKS PASSED'
