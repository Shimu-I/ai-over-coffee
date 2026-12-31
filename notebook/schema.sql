-- The reading notebook: what was in each edition, what you marked, and what you wrote.
-- Anyone can read the papers and the health check. Your marks and answers can be read or changed only with your
-- private key, and so can everything that writes. The tables sit in a schema the web API does not expose, and the
-- only way in is through the functions below.

create schema if not exists notebook;
revoke all on schema notebook from public;

create table if not exists notebook.owner (
  key_hash text primary key                      -- sha256 of the private key; the key itself is never stored
);
create table if not exists notebook.editions (
  day date primary key,
  items jsonb not null
);
alter table notebook.editions add column if not exists serial text, add column if not exists title text;      -- for the list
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
create table if not exists notebook.papers (      -- the PDFs, to open on any later day (about 0.3 MB each)
  day date primary key,
  name text not null,
  pdf bytea not null
);
alter table notebook.papers alter column pdf set storage external;      -- a PDF is already compressed
alter table notebook.papers enable row level security;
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

-- No key: a visitor, who only reads. The right key: the owner. A wrong key is refused.
create or replace function notebook.is_owner(k text) returns boolean
language plpgsql security definer set search_path = '' as $$
begin
  if coalesce(k, '') = '' then
    return false;
  end if;
  perform notebook.check_key(k);
  return true;
end $$;

-- The daily run stores the edition.
create or replace function public.nb_publish(k text, d date, items jsonb) returns void
language plpgsql security definer set search_path = '' as $$
begin
  perform notebook.check_key(k);
  if jsonb_typeof(items) <> 'array' or length(items::text) > 200000 then
    raise exception 'bad items';
  end if;
  insert into notebook.editions as e (day, items, serial, title) values (d, nb_publish.items,
    (select i.v->>'title' from jsonb_array_elements(nb_publish.items) as i(v) where i.v->>'kind' = 'serial' limit 1),
    (select i.v->>'title' from jsonb_array_elements(nb_publish.items) as i(v) where i.v->>'where' = 'front' limit 1))
  on conflict (day) do update set items = excluded.items, serial = excluded.serial, title = excluded.title;
end $$;

-- Editions and marks between two days (at most about a year).
create or replace function public.nb_range(k text, d1 date, d2 date) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  mine boolean := notebook.is_owner(k);
begin
  return jsonb_build_object(
    'editions', coalesce((select jsonb_agg(jsonb_build_object('day', e.day, 'items', e.items) order by e.day)
                          from notebook.editions e where e.day between d1 and least(d2, d1 + 370)), '[]'::jsonb),
    'marks', coalesce((select jsonb_agg(jsonb_build_object('day', m.day, 'item', m.item, 'status', m.status,
                                                           'note', m.note, 'updated_at', m.updated_at))
                       from notebook.marks m where mine and m.day between d1 and least(d2, d1 + 370)), '[]'::jsonb));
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
  perform notebook.is_owner(k);
  return coalesce((select jsonb_agg(e.day order by e.day desc) from notebook.editions e), '[]'::jsonb);
end $$;

-- One row of counts for each day since the first paper, for the dashboard. It only reads.
create or replace function public.nb_stats(k text) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  mine boolean := notebook.is_owner(k);
begin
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
    left join notebook.marks m on mine and m.day = e.day and m.item = i.v->>'id'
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
  perform notebook.is_owner(k);
  return coalesce((select jsonb_agg(jsonb_build_object('at', h.at, 'report', h.report) order by h.at desc)
                   from notebook.health h where h.at > now() - interval '15 days'), '[]'::jsonb);
end $$;

-- A finished PDF goes into the archive.
create or replace function public.nb_keep(k text, d date, name text, pdf text) returns void
language plpgsql security definer set search_path = '' as $$
declare
  file bytea;
begin
  perform notebook.check_key(k);
  if length(nb_keep.pdf) > 4000000 or length(nb_keep.name) > 200 then
    raise exception 'too big';
  end if;
  if pg_database_size(current_database()) > 450000000 then      -- of the free 500 MB: a full database would stop everything
    raise exception 'storage is nearly full';
  end if;
  file := decode(nb_keep.pdf, 'base64');
  if substring(file from 1 for 5) <> convert_to('%PDF-', 'UTF8') then
    raise exception 'not a pdf';
  end if;
  insert into notebook.papers as p (day, name, pdf) values (d, nb_keep.name, file)
  on conflict (day) do update set name = excluded.name, pdf = excluded.pdf;
end $$;

-- Every paper ever published: its day, number, main headline, and whether its PDF is here.
create or replace function public.nb_papers(k text) returns jsonb
language plpgsql security definer set search_path = '' as $$
begin
  perform notebook.is_owner(k);
  return coalesce((select jsonb_agg(jsonb_build_object('day', e.day, 'serial', e.serial, 'title', e.title,
                                                       'kept', p.day is not null) order by e.day desc)
    from notebook.editions e left join notebook.papers p on p.day = e.day), '[]'::jsonb);
end $$;

-- The biggest news of every day, for the page's year-by-year list.
create or replace function public.nb_moments(k text) returns jsonb
language plpgsql security definer set search_path = '' as $$
begin
  perform notebook.is_owner(k);
  return coalesce((select jsonb_agg(jsonb_build_object('when', e.day, 'title', i.v->>'title', 'by', i.v->>'source',
                                                       'url', i.v->>'url', 'why', i.v->>'summary') order by e.day)
    from notebook.editions e cross join lateral jsonb_array_elements(e.items) as i(v)
    where e.items @> '[{"moment": true}]' and i.v @> '{"moment": true}'), '[]'::jsonb);
end $$;

-- One PDF.
create or replace function public.nb_paper(k text, d date) returns jsonb
language plpgsql security definer set search_path = '' as $$
begin
  perform notebook.is_owner(k);
  return (select jsonb_build_object('name', p.name, 'pdf', translate(encode(p.pdf, 'base64'), E'\n', ''))
          from notebook.papers p where p.day = d);
end $$;

-- For the health checker: how full the storage is, and when the GitHub key ends (GitHub says so with every start).
create or replace function public.nb_system(k text) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  ends text;
begin
  perform notebook.check_key(k);
  begin
    execute $q$select h.value from net._http_response r, jsonb_each_text(r.headers) as h(key, value)
      where lower(h.key) = 'github-authentication-token-expiration' order by r.created desc limit 1$q$ into ends;
  exception when others then                     -- without the optional 6:00 start there is no such table
    ends := null;
  end;
  return jsonb_build_object('bytes', pg_database_size(current_database()), 'key_ends', ends);
end $$;

-- Editions from before the list had its own columns.
update notebook.editions e set
  serial = (select i.v->>'title' from jsonb_array_elements(e.items) as i(v) where i.v->>'kind' = 'serial' limit 1),
  title = (select i.v->>'title' from jsonb_array_elements(e.items) as i(v) where i.v->>'where' = 'front' limit 1)
where serial is null and title is null;

revoke all on all functions in schema notebook from public;
revoke all on function public.nb_publish(text, date, jsonb), public.nb_range(text, date, date),
  public.nb_save(text, date, text, text, text), public.nb_days(text), public.nb_stats(text),
  public.nb_check(text, jsonb), public.nb_health(text),
  public.nb_keep(text, date, text, text), public.nb_papers(text), public.nb_paper(text, date), public.nb_system(text), public.nb_moments(text) from public;
grant execute on function public.nb_publish(text, date, jsonb), public.nb_range(text, date, date),
  public.nb_save(text, date, text, text, text), public.nb_days(text), public.nb_stats(text),
  public.nb_check(text, jsonb), public.nb_health(text),
  public.nb_keep(text, date, text, text), public.nb_papers(text), public.nb_paper(text, date), public.nb_system(text), public.nb_moments(text) to anon;
