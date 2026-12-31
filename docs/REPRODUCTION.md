# Reproduction

How to run your own copy, from nothing to a paper in your inbox every morning. Parts 1 to 3 are enough for that.

## 1. Try it on your computer

You need Linux, Python 3.12 or newer, git, and the Liberation fonts.

```bash
sudo apt install git python3-venv fonts-liberation
git clone https://github.com/Shimu-I/ai-over-coffee.git
cd ai-over-coffee
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
scripts/aoc doctor       # checks packages, fonts and the PDF engine
scripts/aoc sample       # a test PDF with made-up stories
scripts/aoc collect      # fetch the real news
scripts/aoc preview      # a PDF of real news, saved in output/
```

`scripts/probe_sources.py` shows which sources answer from your network. Edit the list in `config/sources.yaml`.

## 2. Set up email

Gmail needs an App Password, not your normal one.

1. Turn on 2-Step Verification at <https://myaccount.google.com/security>.
2. Create an App Password at <https://myaccount.google.com/apppasswords>.
3. Run `scripts/aoc setup`, then `scripts/aoc sample --send`.

## 3. Run it every morning for free, with no computer on

1. Fork the repository on GitHub and enable workflows in its **Actions** tab.
2. In **Settings > Secrets and variables > Actions**, add these secrets:

   | Secret | Value |
   |---|---|
   | `AOC_SMTP_USER` | the Gmail address that sends the paper |
   | `AOC_SMTP_PASSWORD` | its App Password |
   | `AOC_MAIL_TO` | who receives it (optional; the sender by default) |

3. In **Actions > Daily edition**, choose **Run workflow** to test it. After that it runs each morning by itself.

The time is in `.github/workflows/daily.yml` (`cron`, in UTC), and the time zone is in `config/config.yaml`.

To keep the PDFs on your computer too, sign in to the [GitHub CLI](https://cli.github.com) with `gh auth login`, then:

```bash
scripts/aoc schedule install --cloud    # checks hourly, saves to Documents/AI Over Coffee
scripts/aoc sync                        # or fetch them now
scripts/aoc health
```

## 4. Switch on the reading notebook (optional)

It saves your answers and marks, and sends weekly and monthly reports. It needs a free
[Supabase](https://supabase.com) project and GitHub Pages.

1. Create a Supabase project, and run `notebook/schema.sql` in its SQL editor.
2. Make a private key:

   ```bash
   python3 -c "import secrets; print(secrets.token_urlsafe(32))"
   ```

3. Store only its fingerprint in Supabase (SQL editor), with your key in place of `YOUR_KEY`:

   ```sql
   insert into notebook.owner values (encode(sha256(convert_to('YOUR_KEY', 'UTF8')), 'hex'));
   ```

4. Add the key itself as the GitHub secret `AOC_NOTES_KEY`.
5. Fill in `site/config.json`: `page` is `https://YOUR_NAME.github.io/ai-over-coffee/`, `api` is the project URL, and
   `key` is the project's **publishable** key (`sb_publishable_...`). Never put a secret key there.
6. In **Settings > Pages**, set the source to **GitHub Actions**. In **Settings > Secrets and variables > Actions >
   Variables**, add `NOTEBOOK` with the value `on`. Commit and push.

The next morning email has a button that opens your notebook. Anyone with that link can open it, so do not forward the email.
To lock out an old link, delete the row in `notebook.owner` and repeat steps 2 to 4.

### Start the paper at a set time (optional)

GitHub's schedule can be late or skip a day. Supabase can start the paper at 06:00 (Dhaka) instead:

1. On GitHub, make a [fine-grained token](https://github.com/settings/personal-access-tokens/new) for this repository
   only, with one permission: **Actions: Read and write**.
2. In Supabase, open **Integrations > Vault** and add a secret named `github_start_key` with the token as its value.
3. Put your repository name in `notebook/morning-start.sql`, and run it in the SQL editor.

GitHub's own schedule stays on as a backup, and only one paper is made a day. To stop it, delete the token on GitHub.

## 5. Or run everything on your own computer

```bash
scripts/aoc schedule install             # hourly collection, 06:30 edition, 08:00 health check
loginctl enable-linger $USER             # also while you are logged out
scripts/aoc schedule status
```

A run missed while the computer was off happens as soon as it is back.

## 6. Check your changes

```bash
PYTHONPATH=src:tests .venv/bin/python -m unittest discover -s tests
pipx run ruff check .
```

To publish a release, after all checks pass:

```bash
git tag v1.0.0 && git push origin v1.0.0
```
