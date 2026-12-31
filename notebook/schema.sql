-- The reading notebook: what was in each edition, what you marked, and what you wrote.
-- Nothing here is readable without your private key. The tables sit in a schema the web API does not
-- expose, and the only way in is through the seven functions below, which check the key first.

create schema if not exists notebook;
revoke all on schema notebook from public;

create table if not exists notebook.owner (
  key_hash text primary key                      -- sha256 of the private key; the key itself is never stored
);
create table if not exists notebook.editions (
  day date primary key,
  items jsonb not null
);
create table if not exists notebook.marks (
  day date not null references notebook.editions(day) on delete cascade,
  item text not null check (length(item) <= 40),
  status text check (status in ('read', 'postponed', 'done')),
  note text check (length(note) <= 20000),
  updated_at timestamptz not null default now(),
  primary key (day, item)
);
create table if not exists notebook.health (      -- what the health checker found, kept for 60 days
  at timestamptz primary key default clock_timestamp(),
  report jsonb not null
);
alter table notebook.health enable row level security;
alter table notebook.owner enable row level security;
alter table notebook.editions enable row level security;
alter table notebook.marks enable row level security;

create or replace function notebook.check_key(k text) returns void
language plpgsql security definer set search_path = '' as $$
begin
  if k is null or not exists (
    select 1 from notebook.owner where key_hash = encode(sha256(convert_to(k, 'UTF8')), 'hex')
  ) then
    raise exception 'wrong key' using errcode = '28000';
  end if;
end $$;

-- The daily run stores the edition.
create or replace function public.nb_publish(k text, d date, items jsonb) returns void
language plpgsql security definer set search_path = '' as $$
begin
  perform notebook.check_key(k);
  if jsonb_typeof(items) <> 'array' or length(items::text) > 200000 then
    raise exception 'bad items';
  end if;
  insert into notebook.editions as e (day, items) values (d, nb_publish.items)
  on conflict (day) do update set items = excluded.items;
end $$;

-- Editions and marks between two days (at most about a year).
create or replace function public.nb_range(k text, d1 date, d2 date) returns jsonb
language plpgsql security definer set search_path = '' as $$
begin
  perform notebook.check_key(k);
  return jsonb_build_object(
    'editions', coalesce((select jsonb_agg(jsonb_build_object('day', e.day, 'items', e.items) order by e.day)
                          from notebook.editions e where e.day between d1 and least(d2, d1 + 370)), '[]'::jsonb),
    'marks', coalesce((select jsonb_agg(jsonb_build_object('day', m.day, 'item', m.item, 'status', m.status,
                                                           'note', m.note, 'updated_at', m.updated_at))
                       from notebook.marks m where m.day between d1 and least(d2, d1 + 370)), '[]'::jsonb));
end $$;

-- One mark or one answer.
create or replace function public.nb_save(k text, d date, item text, status text, note text) returns void
language plpgsql security definer set search_path = '' as $$
begin
  perform notebook.check_key(k);
  if nb_save.status is null and coalesce(nb_save.note, '') = '' then
    delete from notebook.marks m where m.day = d and m.item = nb_save.item;
    return;
  end if;
  insert into notebook.marks as m (day, item, status, note, updated_at)
  values (d, nb_save.item, nb_save.status, nullif(nb_save.note, ''), now())
  on conflict on constraint marks_pkey do update
    set status = excluded.status, note = excluded.note, updated_at = excluded.updated_at;
end $$;

-- The days there are, newest first, for the page's menu.
create or replace function public.nb_days(k text) returns jsonb
language plpgsql security definer set search_path = '' as $$
begin
  perform notebook.check_key(k);
  return coalesce((select jsonb_agg(day order by day desc) from
                   (select day from notebook.editions order by day desc limit 60) x), '[]'::jsonb);
end $$;

-- One row of counts for each day of the last year, for the dashboard. It only reads.
create or replace function public.nb_stats(k text) returns jsonb
language plpgsql security definer set search_path = '' as $$
begin
  perform notebook.check_key(k);
  return coalesce((select jsonb_agg(to_jsonb(x) order by x.day) from (
    select e.day,
           count(*) filter (where i.v->>'kind' = 'story') as stories,
           count(*) filter (where i.v->>'kind' = 'story' and m.status = 'read') as read,
           count(*) filter (where i.v->>'kind' = 'story' and m.status = 'postponed') as postponed,
           count(*) filter (where i.v->>'kind' = 'question') as questions,
           count(*) filter (where i.v->>'kind' = 'question' and m.note is not null) as answered,
           count(*) filter (where i.v->>'kind' = 'todo') as todos,
           count(*) filter (where i.v->>'kind' = 'todo' and m.status = 'done') as done
    from notebook.editions e
    cross join lateral jsonb_array_elements(e.items) as i(v)
    left join notebook.marks m on m.day = e.day and m.item = i.v->>'id'
    where e.day > current_date - 366
    group by e.day) x), '[]'::jsonb);
end $$;

-- The health checker saves what it found.
create or replace function public.nb_check(k text, report jsonb) returns void
language plpgsql security definer set search_path = '' as $$
begin
  perform notebook.check_key(k);
  if jsonb_typeof(nb_check.report) <> 'object' or length(nb_check.report::text) > 10000 then
    raise exception 'bad report';
  end if;
  insert into notebook.health (report) values (nb_check.report);
  delete from notebook.health h where h.at < now() - interval '60 days';
end $$;

-- The checks of the last 15 days, newest first.
create or replace function public.nb_health(k text) returns jsonb
language plpgsql security definer set search_path = '' as $$
begin
  perform notebook.check_key(k);
  return coalesce((select jsonb_agg(jsonb_build_object('at', h.at, 'report', h.report) order by h.at desc)
                   from notebook.health h where h.at > now() - interval '15 days'), '[]'::jsonb);
end $$;

revoke all on all functions in schema notebook from public;
revoke all on function public.nb_publish(text, date, jsonb), public.nb_range(text, date, date),
  public.nb_save(text, date, text, text, text), public.nb_days(text), public.nb_stats(text),
  public.nb_check(text, jsonb), public.nb_health(text) from public;
grant execute on function public.nb_publish(text, date, jsonb), public.nb_range(text, date, date),
  public.nb_save(text, date, text, text, text), public.nb_days(text), public.nb_stats(text),
  public.nb_check(text, jsonb), public.nb_health(text) to anon;
