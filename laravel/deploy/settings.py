"""Print the settings laravel/deploy/remote.sh reads on stdin: the server's .env (KEY='value') and DEPLOY_* lines.
Run by .github/workflows/deploy-laravel.yml with the GitHub secrets and variables in its environment."""
import os
import re
import sys


def q(v):                                     # a double-quoted .env value: \, " and $ escaped (phpdotenv)
    if "\n" in v or "\r" in v:
        sys.exit("a setting has a line break in it")
    return '"' + v.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$") + '"'


def need(k):
    v = os.environ.get(k, "").strip()
    if not v:
        sys.exit(f"::error::{k} is not set: see laravel/HOSTINGER.md")
    return v


def e(k, d=""):                               # a setting, without the line end Windows may add when piping
    return os.environ.get(k, d).strip()


site, admin = need("SITE_HOST"), need("ADMIN_HOST")
for h in (site, admin):
    if not re.fullmatch(r"[a-z0-9.-]+", h):
        sys.exit(f"::error::{h}: a host name only, such as new.statistics.mv")
docroots = need("DOCROOTS")
if not re.fullmatch(r"[A-Za-z0-9_./, -]+", docroots):
    sys.exit("::error::HOSTINGER_DOCROOTS: folder paths separated by commas")
php = e("HOSTINGER_PHP", "").strip()
if php and not re.fullmatch(r"[A-Za-z0-9_./-]+", php):
    sys.exit("::error::HOSTINGER_PHP: a path such as /opt/alt/php83/usr/bin/php")
flag = lambda k: "true" if e(k, "").strip() not in ("", "0", "false") else "false"
# the test copy (the "test" branch, at new.statistics.mv): its own app database, a SQLite file that remote.sh puts in
# its shared folder, so its forms and migrations never touch the live MySQL; the live site's data; no admin portal
test = e("DEPLOY_TARGET") == "test"

env = {
    "APP_NAME": "statistics.mv", "APP_ENV": "production", "APP_DEBUG": "false", "APP_KEY": need("APP_KEY"),
    "APP_URL": f"https://{site}", "LOG_CHANNEL": "daily", "LOG_DAILY_DAYS": "14", "LOG_LEVEL": "warning",
    **({"DB_CONNECTION": "sqlite"} if test else {
        "DB_CONNECTION": "mysql", "DB_HOST": e("DB_HOST", "") or "localhost", "DB_PORT": "3306",
        "DB_DATABASE": need("DB_DATABASE"), "DB_USERNAME": need("DB_USERNAME"), "DB_PASSWORD": need("DB_PASSWORD")}),
    "SESSION_DRIVER": "database", "SESSION_SECURE_COOKIE": "true", "CACHE_STORE": "file", "QUEUE_CONNECTION": "sync",
    "ADMIN_HOST": admin, "TURNSTILE_SITEKEY": e("TURNSTILE_SITEKEY", ""), "TURNSTILE_SECRET": e("TURNSTILE_SECRET", ""),
    "GITHUB_DATA_TOKEN": e("GITHUB_DATA_TOKEN", ""), "NOINDEX": flag("NOINDEX"), "COMING_SOON": flag("COMING_SOON"),
    "TEST_SITE": "true" if test else "false",
    "GA_MEASUREMENT_ID": "" if test else e("GA_MEASUREMENT_ID", "").strip(),   # the test copy stays out of the figures
    "TRUSTED_PROXIES": e("TRUSTED_PROXIES", ""),
}
# sign-in codes are emailed (Admin\AuthController); with no MAIL_USERNAME the site says mail is not set up
mail_user = e("MAIL_USERNAME", "")
if mail_user:
    port = e("MAIL_PORT", "") or "587"
    if not port.isdigit():
        sys.exit("::error::MAIL_PORT: a number, such as 587")
    env.update({
        "MAIL_MAILER": "smtp", "MAIL_HOST": e("MAIL_HOST", "") or "smtp.gmail.com", "MAIL_PORT": port,
        "MAIL_SCHEME": "smtps" if port == "465" else "smtp", "MAIL_USERNAME": mail_user,
        "MAIL_PASSWORD": e("MAIL_PASSWORD", "").replace(" ", ""),     # Google shows app passwords in groups of four
        "MAIL_FROM_ADDRESS": e("MAIL_FROM_ADDRESS", "") or mail_user, "MAIL_FROM_NAME": "statistics.mv admin",
    })
else:
    env["MAIL_MAILER"] = "log"
for k, v in env.items():
    print(f"{k}={q(v)}")
print(f"DEPLOY_DOCROOTS={docroots}")
print(f"DEPLOY_PHP={php}")
print(f"DEPLOY_IMPORT_REPORTS={'1' if e('IMPORT_REPORTS') == '1' and not test else '0'}")
if test:
    print("DEPLOY_DATA_FROM=statistics-mv/shared/data/current")     # the live site's data, from your home folder
