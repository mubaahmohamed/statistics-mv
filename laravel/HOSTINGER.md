# Putting statistics.mv on Hostinger

This puts the Laravel site on Hostinger Premium shared hosting. Two GitHub workflows then keep it up to date:
- **Deploy Laravel (Hostinger)** (`.github/workflows/deploy-laravel.yml`): runs when the app changes;
- **Deploy data (Hostinger)** (`.github/workflows/deploy-data.yml`): runs after every data update.

Until you set this up, both workflows run, do nothing and say so. The Cloudflare Pages sites are not touched.

The first home is a **trial address**, hidden from search engines:
- `new.statistics.mv`, with its admin portal at `admin-new.statistics.mv`;
- statistics.mv itself moves only at the last step, when you decide.

Every secret lives in GitHub. The deploy writes the server's `.env` from them each time, so you never edit files on
the server.

## 1. In Hostinger's hPanel
1. **Websites → Add website:** add `statistics.mv`. When asked about the domain, choose to keep your current DNS
   (it stays at Cloudflare).
2. **Domains → Subdomains:** create `new` and `admin-new`.
   - Note each one's folder; usually `domains/statistics.mv/public_html/new` and `.../admin-new`.
   - These are the web folders the deploy fills.
3. **Advanced → PHP configuration:** choose **PHP 8.3**. Make sure these extensions are ticked: `nd_pdo_mysql` (that is
   pdo_mysql), `pdo_sqlite`, `mbstring`, `fileinfo`, `intl`. openssl, tokenizer and ctype are always on.
4. **Databases → MySQL databases:** create a database and a user with a long random password.
   - Hostinger shows the names with a prefix, such as `u123456789_stats`.
5. **Advanced → SSH access:** turn SSH on.
   - Note the IP (host), port (usually 65002) and username.
6. **Security → SSL:** install the free certificate for `new.statistics.mv` and `admin-new.statistics.mv`.
   - Then turn on **Force HTTPS** for both.

## 2. A key just for deploys (on your own computer)
Make a new SSH key with no passphrase, used only by the workflows:
```bash
ssh-keygen -t ed25519 -C "statistics-mv deploy" -N "" -f statistics-mv-deploy
```
- In hPanel → SSH access → **SSH keys**, add the contents of `statistics-mv-deploy.pub`.
- The other file, `statistics-mv-deploy`, is the private key: it goes into a GitHub secret below. Delete it from your
  computer after that.

The server's own key, which the workflows check, so they only ever talk to your server (use the host and port from
1.5):
```bash
ssh-keyscan -p 65002 YOUR_HOSTINGER_IP
```

An `APP_KEY` (it encrypts the stored emails and the sign-in cookies). Keep it: changing it later makes the stored
emails unreadable.
```bash
echo "base64:$(openssl rand -base64 32)"
```

## 3. Cloudflare
- **DNS:** add A records `new` and `admin-new`, pointing to the Hostinger website's IP (hPanel shows it), as
  **DNS only** (grey cloud).
- **Turnstile:** add `new.statistics.mv` to the widget's hostnames.

## 4. GitHub → Settings → Secrets and variables → Actions
**The quick way, on Windows:** a script fills in all of this section for you.
1. Install GitHub's command-line tool once, then open a new PowerShell window and sign in:
   ```powershell
   winget install GitHub.cli
   ```
   ```powershell
   gh auth login
   ```
2. Download [`deploy/setup-github.ps1`](deploy/setup-github.ps1) (on GitHub: open it, then "Download raw file") to your
   home folder, next to `statistics-mv-deploy`, and run it:
   ```powershell
   cd $HOME
   ```
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\setup-github.ps1
   ```
   - It asks for the SSH details, the database and, if you have them, the Turnstile secret and data-import token.
   - It makes the APP_KEY (only the first time), reads the server's key, checks the deploy key signs in, and saves
     everything. It can then start the first deploy.
   - Run it again any time to change a value; press Enter to keep the rest.

**By hand,** if you prefer:

**Secrets:**

| Name | Value |
|---|---|
| `HOSTINGER_SSH_HOST` | the SSH IP from 1.5 |
| `HOSTINGER_SSH_PORT` | the SSH port (if not 65002) |
| `HOSTINGER_SSH_USER` | the SSH username |
| `HOSTINGER_SSH_KEY` | the whole private key file `statistics-mv-deploy` |
| `APP_KEY` | the `base64:...` line from step 2 |
| `DB_DATABASE`, `DB_USERNAME`, `DB_PASSWORD` | from 1.4 |
| `TURNSTILE_SECRET` | the Turnstile widget's secret key |
| `DATA_IMPORT_TOKEN` | the admin portal's Data imports: see below |

`DATA_IMPORT_TOKEN` is made at GitHub → Settings → Developer settings → Fine-grained tokens:
- this repository only;
- Contents read and write, and Actions read and write;
- set a reminder before it expires.

**Variables:**

| Name | Value |
|---|---|
| `HOSTINGER_KNOWN_HOSTS` | the lines `ssh-keyscan` printed |
| `HOSTINGER_DOCROOTS` | the two web folders from 1.2, separated by a comma, e.g. `domains/statistics.mv/public_html/new,domains/statistics.mv/public_html/admin-new` |
| `SITE_HOST` | `new.statistics.mv` |
| `ADMIN_HOST` | `admin-new.statistics.mv` |
| `NOINDEX` | `1` (the trial is hidden from search engines) |
| `TURNSTILE_SITEKEY` | already there for the test site |
| `COMING_SOON` | optional: `1` shows only the coming soon page |
| `GA_MEASUREMENT_ID` | optional: the Google Analytics 4 measurement ID (`G-…`); adds the Google tag to the live site (never the test copy or admin) |
| `HOSTINGER_PHP` | optional: only if the deploy says the command-line PHP is too old, e.g. `/opt/alt/php83/usr/bin/php` |
| `DB_HOST` | optional: only if hPanel names a host other than `localhost` |
| `TRUSTED_PROXIES` | optional: only if the site is proxied through Cloudflare (orange cloud): Cloudflare's IP ranges, comma-separated |

## 5. First deploy
1. **Actions → Deploy Laravel (Hostinger) → Run workflow.**
   - It runs the tests, uploads the app, creates the MySQL tables and puts it live.
   - It says "no data yet" the first time.
2. **Actions → Deploy data (Hostinger) → Run workflow.**
   - It builds the database (about 10 minutes, as for the test site), uploads it and builds the pages.
   - From now on it runs by itself after every data update.
3. Open `https://new.statistics.mv`: it should match statistics.mv, apart from the coming soon page.

## 6. Your admin account
Connect once over SSH, from your computer:
```bash
ssh -p 65002 YOUR_SSH_USER@YOUR_HOSTINGER_IP
```
Then make your account. It asks for a password of at least 12 characters:
```bash
cd statistics-mv/current && php artisan admin:user you@example.com --role=admin
```
Use an address you can read: each sign-in emails a 6-digit code to it (see "Email for sign-in codes" below).
Open `https://admin-new.statistics.mv`, sign in with the email and password, then type the code from the email.
- Add staff the same way with `--role=staff`.
- A forgotten password: `--password`.

### Email for sign-in codes
The codes are sent from a Gmail account (any SMTP mailbox works).
1. In that Google account, turn on 2-Step Verification (myaccount.google.com/security).
2. At myaccount.google.com/apppasswords, make an app password named `statistics.mv`. Google shows 16 letters.
3. Save both as GitHub secrets. Each command asks for the value, so it never shows on the screen or in history:
   ```powershell
   gh secret set MAIL_USERNAME --repo mubaahmohamed/statistics-mv
   ```
   ```powershell
   gh secret set MAIL_PASSWORD --repo mubaahmohamed/statistics-mv
   ```
4. Run **Deploy Laravel (Hostinger)** again.

Another mailbox: also set the variables `MAIL_HOST`, `MAIL_PORT` (587, or 465) and, if the sender differs from the
login, `MAIL_FROM_ADDRESS`.

## 7. Bring over the existing error reports (once)
Run **Deploy Laravel (Hostinger)** with "Also bring the error reports kept as GitHub issues into the database" ticked.
- The reports keep their numbers, status and replies.
- Reporters' emails were kept by Cloudflare and are not brought over.

## 8. Moving statistics.mv (only when you decide)
1. In hPanel, add `admin` as a subdomain (its folder is `domains/statistics.mv/public_html/admin`).
   - The subdomain folders sit inside the main one, so statistics.mv/admin/ would reach them. The app sends
     statistics.mv/admin/ to admin.statistics.mv, answers 404 for any other folder, and sends www.statistics.mv
     to statistics.mv (`app/Http/Middleware/CanonicalHost.php`).
2. **Variables:**
   - `SITE_HOST` = `statistics.mv`, `ADMIN_HOST` = `admin.statistics.mv`;
   - `HOSTINGER_DOCROOTS` = `domains/statistics.mv/public_html,domains/statistics.mv/public_html/admin`;
   - delete `NOINDEX`;
   - set `COMING_SOON` = `1` while the coming soon page should stay.
3. Run "Deploy Laravel", then "Deploy data". The log ends with "live in" for both folders.
4. **Cloudflare DNS → Add record**, all type A to the Hostinger IP, **DNS only**: `admin` and `www` first (they
   don't touch the live site), then wait in hPanel → SSL until admin.statistics.mv is "Active".
5. **Switch statistics.mv:** in Workers & Pages, open the Worker or Pages project that serves statistics.mv today →
   Settings → Domains & Routes (Pages: Custom domains), and remove `statistics.mv`. Then add the A record `@` to the
   Hostinger IP, DNS only. Leave the MX, TXT and mail records as they are. Turnstile's hostname `statistics.mv`
   already covers the subdomains.
6. **hPanel → SSL:** wait until statistics.mv and admin.statistics.mv are "Active" (usually minutes; until then the
   browser may warn about the certificate).
7. Check the site: the coming soon page, www and /admin/ redirecting, /privacy/, and signing in to the admin portal.
   - **Going back:** delete the `@` A record and add the custom domain to the Worker (or Pages) again.
8. **Launching later:** delete `COMING_SOON` and run "Deploy Laravel".
9. When you are sure: delete the trial subdomains (`new`, `admin-new`) in hPanel and their two DNS records. Later,
   retire the Cloudflare Pages project and the `functions/` folder.

## How a deploy works
- **The app:** `~/statistics-mv/releases/<commit>-<run>/`. The last 3 are kept; to go back, re-run an older
  "Deploy Laravel" run.
- **A new release goes live** only after its tests, its database migration and its caches have worked. Until then
  the release before keeps serving.
- **The web folders** get an `index.php` that starts the current release, the app's `.htaccess`, and links to
  `assets`, `warehouse` and `db`.
  - Hostinger's placeholder page (`default.php`) is moved to `~/statistics-mv/shared/replaced/`.
- **The data:** `~/statistics-mv/shared/data/<run>/`, switched in one step. The last 2 are kept.
- **Logs:** `~/statistics-mv/shared/storage/logs/`.

## If something goes wrong
- **"web folder ... does not exist":** check `HOSTINGER_DOCROOTS` against hPanel's File Manager. Paths are from
  your home folder.
- **"PHP ... is too old":** set `HOSTINGER_PHP` (hPanel's PHP page shows the version; ask Hostinger support for
  the command-line path).
- **"Host key verification failed":** `HOSTINGER_KNOWN_HOSTS` does not match: run `ssh-keyscan` again.
- **A 500 error page:** look at the newest file in `shared/storage/logs/`.
  - If the log is empty, the `.htaccess` may not be allowed: ask Hostinger to allow `.htaccess` overrides and
    symbolic links (`SymLinksIfOwnerMatch`).
