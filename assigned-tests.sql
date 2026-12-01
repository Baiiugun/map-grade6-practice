-- Apply in the existing MAP Supabase SQL Editor after setup.sql.
begin;

create table if not exists public.map_g6_tests (
  id uuid primary key default gen_random_uuid(),
  student text not null check (student ~ '^[A-Z]{1,12}[0-9]{0,4}$'),
  paper_ids text[] not null check (cardinality(paper_ids) > 0),
  created_at timestamptz not null default now(),
  submitted_at timestamptz
);

create index if not exists map_g6_tests_student_recent
  on public.map_g6_tests (student, created_at desc, id);

create table if not exists public.map_g6_test_attempts (
  test_id uuid not null references public.map_g6_tests (id),
  paper_id text not null references public.map_g6_papers (id),
  attempt_id uuid not null unique references public.map_g6_attempts (id),
  primary key (test_id, paper_id)
);

alter table public.map_g6_tests enable row level security;
alter table public.map_g6_test_attempts enable row level security;
revoke all on public.map_g6_tests, public.map_g6_test_attempts from public, anon, authenticated;

create or replace function public.map_g6_test_paper_info(p_paper jsonb)
returns jsonb
language sql immutable set search_path = ''
as $$
  select jsonb_build_object(
    'id', p_paper -> 'id',
    'subject', p_paper -> 'subject',
    'grade', p_paper -> 'grade',
    'difficulty', p_paper -> 'difficulty',
    'domain', p_paper -> 'domain',
    'kind', p_paper -> 'kind',
    'number', p_paper -> 'number',
    'question_count', jsonb_array_length(p_paper -> 'questions')
  );
$$;

create or replace function public.map_g6_create_test(p_student text, p_paper_ids text[])
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  student_alias text := upper(btrim(coalesce(p_student, '')));
  available_count integer;
  test_id uuid;
begin
  if public.is_teacher() is not true then
    raise exception 'MAP_TEST_TEACHER' using errcode = '42501';
  end if;
  if student_alias !~ '^[A-Z]{1,12}[0-9]{0,4}$'
    or array_ndims(p_paper_ids) is distinct from 1 then
    raise exception 'MAP_TEST_INVALID';
  end if;

  select count(*) into available_count
  from public.map_g6_papers p
  where p.id = any(p_paper_ids)
    and p.paper ->> 'subject' in ('Reading', 'Language Usage')
    and split_part(lower(coalesce(p.paper ->> 'locale', 'en')), '-', 1) = 'en'
    and jsonb_array_length(p.paper -> 'questions') between 1 and 100;
  if available_count <> cardinality(p_paper_ids) then
    raise exception 'MAP_TEST_PAPERS';
  end if;

  insert into public.map_g6_tests (student, paper_ids)
    values (student_alias, p_paper_ids)
    returning id into test_id;
  return jsonb_build_object('id', test_id);
end;
$$;

create or replace function public.map_g6_student_tests(p_class_code uuid, p_student text)
returns jsonb
language plpgsql stable security definer set search_path = ''
as $$
declare
  student_alias text := upper(btrim(coalesce(p_student, '')));
begin
  perform public.map_g6_check_code(p_class_code);
  if student_alias !~ '^[A-Z]{1,12}[0-9]{0,4}$' then
    raise exception 'MAP_TEST_STUDENT';
  end if;

  return coalesce((
    select jsonb_agg(jsonb_build_object(
      'id', t.id,
      'created_at', t.created_at,
      'submitted_at', t.submitted_at,
      'papers', (
        select jsonb_agg(public.map_g6_test_paper_info(p.paper) order by a.pos)
        from unnest(t.paper_ids) with ordinality a(id, pos)
        join public.map_g6_papers p on p.id = a.id
      )
    ) order by t.created_at desc, t.id)
    from public.map_g6_tests t where t.student = student_alias
  ), '[]'::jsonb);
end;
$$;

create or replace function public.map_g6_submit_test(
  p_class_code uuid, p_student text, p_test_id uuid, p_answers jsonb
)
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  test_row public.map_g6_tests;
  student_alias text := upper(btrim(coalesce(p_student, '')));
  paper_id text;
  question_ids text[];
  paper_answers jsonb;
  attempt_id uuid;
begin
  perform public.map_g6_check_code(p_class_code);
  select * into test_row from public.map_g6_tests t
    where t.id = p_test_id and t.student = student_alias for update;
  if not found then
    raise exception 'MAP_TEST_NOT_FOUND' using errcode = '42501';
  end if;
  if test_row.submitted_at is not null then
    return jsonb_build_object('id', test_row.id, 'submitted_at', test_row.submitted_at);
  end if;
  if jsonb_typeof(p_answers) is distinct from 'object' then
    raise exception 'MAP_TEST_ANSWERS';
  end if;
  if (select count(*) from jsonb_object_keys(p_answers)) <> cardinality(test_row.paper_ids) then
    raise exception 'MAP_TEST_ANSWERS';
  end if;

  foreach paper_id in array test_row.paper_ids loop
    select array_agg(q.value ->> 'id' order by q.pos) into question_ids
      from public.map_g6_papers p
      cross join lateral jsonb_array_elements(p.paper -> 'questions') with ordinality q(value, pos)
      where p.id = paper_id;
    paper_answers := p_answers -> paper_id;
    if question_ids is null or jsonb_typeof(paper_answers) is distinct from 'object' then
      raise exception 'MAP_TEST_ANSWERS';
    end if;
    if not (paper_answers ?& question_ids)
      or (select count(*) from jsonb_object_keys(paper_answers)) <> cardinality(question_ids) then
      raise exception 'MAP_TEST_ANSWERS';
    end if;

    attempt_id := gen_random_uuid();
    perform public.map_g6_save(
      p_class_code, attempt_id, gen_random_uuid(), student_alias, paper_id,
      question_ids, paper_answers, 1, true
    );
    insert into public.map_g6_test_attempts (test_id, paper_id, attempt_id)
      values (test_row.id, paper_id, attempt_id);
  end loop;

  update public.map_g6_tests as t set submitted_at = now() where t.id = test_row.id
    returning t.submitted_at into test_row.submitted_at;
  return jsonb_build_object('id', test_row.id, 'submitted_at', test_row.submitted_at);
end;
$$;

create or replace function public.map_g6_teacher_tests()
returns jsonb
language plpgsql stable security definer set search_path = ''
as $$
begin
  if public.is_teacher() is not true then
    raise exception 'MAP_TEST_TEACHER' using errcode = '42501';
  end if;
  return coalesce((
    select jsonb_agg(jsonb_build_object(
      'id', t.id,
      'student', t.student,
      'created_at', t.created_at,
      'submitted_at', t.submitted_at,
      'paper_count', cardinality(t.paper_ids),
      'question_count', (
        select sum(jsonb_array_length(p.paper -> 'questions'))
        from public.map_g6_papers p where p.id = any(t.paper_ids)
      )
    ) order by t.created_at desc, t.id)
    from public.map_g6_tests t
  ), '[]'::jsonb);
end;
$$;

create or replace function public.map_g6_teacher_test_report(p_test_id uuid)
returns jsonb
language plpgsql stable security definer set search_path = ''
as $$
declare
  test_row public.map_g6_tests;
begin
  if public.is_teacher() is not true then
    raise exception 'MAP_TEST_TEACHER' using errcode = '42501';
  end if;
  select * into test_row from public.map_g6_tests t where t.id = p_test_id;
  if not found then
    raise exception 'MAP_TEST_NOT_FOUND';
  end if;

  return jsonb_build_object(
    'id', test_row.id,
    'student', test_row.student,
    'created_at', test_row.created_at,
    'submitted_at', test_row.submitted_at,
    'papers', (
      select jsonb_agg(public.map_g6_test_paper_info(p.paper) || jsonb_build_object(
        'questions', case when test_row.submitted_at is null then '[]'::jsonb else (
          select jsonb_agg(jsonb_build_object(
            'id', q.value ->> 'id',
            'number', q.value -> 'number',
            'stem', q.value ->> 'stem',
            'answer', a.answers ->> (q.value ->> 'id'),
            'key', q.value -> 'key',
            'mark', coalesce(nullif(a.grading -> (q.value ->> 'id') ->> 'mark', ''), a.marks[q.pos::integer])
          ) order by q.pos)
          from jsonb_array_elements(p.paper -> 'questions') with ordinality q(value, pos)
        ) end
      ) order by i.pos)
      from unnest(test_row.paper_ids) with ordinality i(id, pos)
      join public.map_g6_papers p on p.id = i.id
      left join public.map_g6_test_attempts ta on ta.test_id = test_row.id and ta.paper_id = p.id
      left join public.map_g6_attempts a on a.id = ta.attempt_id
    )
  );
end;
$$;

revoke all on function public.map_g6_test_paper_info(jsonb),
  public.map_g6_create_test(text, text[]), public.map_g6_student_tests(uuid, text),
  public.map_g6_submit_test(uuid, text, uuid, jsonb), public.map_g6_teacher_tests(),
  public.map_g6_teacher_test_report(uuid) from public, anon, authenticated;
grant execute on function public.map_g6_create_test(text, text[]), public.map_g6_teacher_tests(),
  public.map_g6_teacher_test_report(uuid) to authenticated;
grant execute on function public.map_g6_student_tests(uuid, text),
  public.map_g6_submit_test(uuid, text, uuid, jsonb) to anon, authenticated;

notify pgrst, 'reload schema';
commit;
