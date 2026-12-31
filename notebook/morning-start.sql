-- Optional: starts the daily paper at 06:00 in Dhaka and the health check during the day, because
-- GitHub's own schedule can be late or skip a day.
-- It needs a GitHub key saved in Supabase's Vault under the name github_start_key (see docs/MORNING-KEY.md).
-- Without that key it does nothing. Starting a paper that is already made does nothing either.
-- In your own copy, change the repository name below.

create extension if not exists pg_cron;
create extension if not exists pg_net with schema extensions;
create schema if not exists notebook;

create or replace function notebook.start_job(file text, inputs jsonb default '{}'::jsonb) returns bigint
language plpgsql security definer set search_path = '' as $$
declare
  k text;
begin
  select btrim(decrypted_secret, E' \t\r\n') into k from vault.decrypted_secrets where name = 'github_start_key';
  if coalesce(k, '') = '' then
    return null;
  end if;
  return net.http_post(
    url := 'https://api.github.com/repos/Shimu-I/ai-over-coffee/actions/workflows/' || file || '/dispatches',
    headers := jsonb_build_object('Authorization', 'Bearer ' || k, 'Accept', 'application/vnd.github+json',
      'Content-Type', 'application/json', 'User-Agent', 'morning-start', 'X-GitHub-Api-Version', '2022-11-28'),
    body := jsonb_build_object('ref', 'master', 'inputs', inputs),
    timeout_milliseconds := 20000);
end $$;
create or replace function notebook.start_paper() returns bigint
language sql security definer set search_path = '' as $$ select notebook.start_job('daily.yml') $$;
create or replace function notebook.start_check() returns bigint
language sql security definer set search_path = '' as $$ select notebook.start_job('health.yml', '{"by": "supabase"}') $$;
revoke all on function notebook.start_job(text, jsonb), notebook.start_paper(), notebook.start_check() from public, anon, authenticated;

-- Times are UTC. The second start covers a GitHub hiccup at the first.
select cron.schedule('start-paper', '0 0 * * *', 'select notebook.start_paper()');
select cron.schedule('start-paper-again', '20 0 * * *', 'select notebook.start_paper()');
-- The health check, at 06:45, 09:45, 12:45, 15:45 and 21:45 in Dhaka.
select cron.schedule('check-paper', '45 0,3,6,9,15 * * *', 'select notebook.start_check()');

-- The timer's own log would grow forever.
select cron.schedule('tidy', '30 2 * * 0', $$delete from cron.job_run_details where end_time < now() - interval '60 days'$$);
