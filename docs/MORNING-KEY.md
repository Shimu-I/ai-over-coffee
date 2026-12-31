# The 6:00 start: how to make, replace and test its key

Supabase starts the paper at 06:00 in Dhaka, and again at 06:20 in case the first start fails. To be allowed to do that,
it needs a key from GitHub. This page shows how to make that key yourself.

You need this page when:

- you set up the 6:00 start for the first time
- the old key has expired, was deleted, or may have been seen by someone else

**Never put the key in a chat, an email, a screenshot or a file in this project.** This repository is public.

## 1. Make the key on GitHub

1. Open [GitHub's new key page](https://github.com/settings/personal-access-tokens/new). By hand, it is your photo >
   **Settings > Developer settings > Personal access tokens > Fine-grained tokens > Generate new token**.
2. Fill it in:

   | Field | What to choose |
   |---|---|
   | Token name | `morning paper` (add the year if that name is taken, such as `morning paper 2027`) |
   | Resource owner | Your own account |
   | Expiration | One year is a good choice. "No expiration" works too, but a leaked key then works until you delete it |
   | Repository access | **Only select repositories**, then `ai-over-coffee` |
   | Permissions | **Add permissions > Actions**, then change it to **Read and write** |

   GitHub adds "Metadata: Read-only" by itself. Leave everything else off.
3. Press **Generate token** and copy the key. It starts with `github_pat_`. GitHub shows it only once, so keep the page
   open until the next part is done.

## 2. Save it in Supabase

1. Open your project on [Supabase](https://supabase.com/dashboard), then **Integrations > Vault > Secrets**.
2. **First time:** press **Add new secret**. The name must be exactly `github_start_key`, and the secret is the key.

   **Replacing an old key:** find `github_start_key` in the list, edit it, and paste the new key over the old one. Do not
   add a second secret.
3. Save.

If you are building your own copy, also run [notebook/morning-start.sql](../notebook/morning-start.sql) once in the SQL
editor, with your repository name in it. That creates the two daily starts.

## 3. Test it

In Supabase, open the **SQL Editor** and run this:

```sql
select notebook.start_paper();
```

It shows a number if it found the key, and `NULL` if it did not. Wait ten seconds, then run this:

```sql
select status_code, content, error_msg from net._http_response order by id desc limit 1;
```

| Result | What it means |
|---|---|
| 200 or 204 | It works. A new run also appears under **Actions > Daily edition** on GitHub |
| 401 | The key is wrong or has expired. Copy it again, or make a new one |
| 403 or 404 | The key works but may not do this. Check that it covers `ai-over-coffee`, and that Actions is **Read and write** |
| `NULL` in the first step | The secret is missing, or its name is not exactly `github_start_key` |

If today's paper was already sent, the test does not send it again. If it was not, the test makes and sends it.

## 4. Delete the old key

After the new key passes the test, open [your list of keys](https://github.com/settings/personal-access-tokens) and delete
the old one.

## 5. Set the next reminder

You do not have to. The health check reads the end date of whatever key you use, and emails you once a week from 20 days
before. The first key also has a reminder in the morning email, set under `reminders` in
[config/config.yaml](../config/config.yaml).

## If the key stops working

The paper does not stop. GitHub's own schedule is still there as a backup, but it can be late or skip a day. If papers
start to come late, test the key as above.

To switch the 6:00 start off, delete the key on GitHub.
