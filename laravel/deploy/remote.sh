#!/usr/bin/env bash
# Runs on the Hostinger server, started over SSH by .github/workflows/deploy-laravel.yml and deploy-data.yml.
#
#   remote.sh release <id>   puts the app uploaded to releases/<id>.new live; the settings come on stdin (KEY='value'
#                            lines for .env, and DEPLOY_* lines for this script), never on the command line
#   remote.sh data <id>      puts the data uploaded to shared/data/<id>.new live and refreshes the pages
#
# Layout (STATS_HOME, by default ~/statistics-mv; the test copy uses ~/statistics-mv-test; see laravel/HOSTINGER.md):
#   releases/<id>/              the app; current -> releases/<id> (for artisan)
#   shared/.env                 written here from the settings (mode 600)
#   shared/storage/             logs, cache, sessions, advert pictures, kept across releases
#   shared/data/<id>/           statistics.db, extras.json, admin/, warehouse/, db/; shared/data/current -> <id>
#   shared/replaced/            files moved out of the web folders (Hostinger's placeholder pages)
# Each web folder (DEPLOY_DOCROOTS) gets an index.php that starts releases/<id> by its full path, the app's .htaccess
# and favicon, and links to assets/, warehouse/ and db/. Swapping that index.php (by rename) is the moment a release
# goes live, so if anything before it fails, the release before keeps serving.
set -euo pipefail
umask 022

mode=${1:-}
id=${2:-}
[[ "$id" =~ ^[A-Za-z0-9._-]+$ ]] || { echo "usage: remote.sh release|data <id>" >&2; exit 2; }
BASE=${STATS_HOME:-$HOME/statistics-mv}
SHARED=$BASE/shared
say() { echo "[deploy] $*"; }
die() { echo "::error::$*" >&2; exit 1; }

swap_link() {      # swap_link <target> <link>: point the link at the target in one rename
    ln -sfn "$1" "$2.tmp.$$"
    mv -Tf "$2.tmp.$$" "$2"
}

keep_newest() {    # keep_newest <dir> <n> <in use>: remove all but the n newest entries (never the one in use)
    local dir=$1 n=$2 used=$3 d
    ls -1dt "$dir"/*/ 2>/dev/null | sed 's#/$##' | grep -v '\.new$' | tail -n +"$((n + 1))" | while read -r d; do
        [ "$(readlink -f "$d")" = "$(readlink -f "$used")" ] && continue
        say "removing $d"
        rm -r -- "$d"
    done
}

mkdir -p "$SHARED"/storage/app/private "$SHARED"/storage/framework/{cache/data,sessions,views} "$SHARED"/storage/logs \
    "$SHARED"/data "$SHARED"/replaced "$BASE"/releases

if [ "$mode" = release ]; then
    REL=$BASE/releases/$id
    [ -d "$REL.new" ] || die "nothing uploaded at $REL.new"
    [ ! -e "$REL" ] || die "$REL is there already"
    mv "$REL.new" "$REL"

    # the settings, from stdin, into a private file
    settings=$(umask 077; mktemp)
    trap 'rm -f "$settings"' EXIT
    cat > "$settings"
    get() { { grep -E "^$1=" "$settings" || true; } | tail -n 1 | cut -d= -f2-; }
    PHP=$(get DEPLOY_PHP); PHP=${PHP:-php}
    DOCROOTS=$(get DEPLOY_DOCROOTS | tr ',' ' ')
    [ -n "$DOCROOTS" ] || die "DEPLOY_DOCROOTS is empty: set the HOSTINGER_DOCROOTS variable"

    # PHP and its modules
    "$PHP" -r 'exit(version_compare(PHP_VERSION, "8.2.0") >= 0 ? 0 : 1);' ||
        die "$("$PHP" -r 'echo PHP_VERSION;') is too old: choose PHP 8.3 in hPanel, or set HOSTINGER_PHP (e.g. /opt/alt/php83/usr/bin/php)"
    for m in pdo_sqlite mbstring openssl tokenizer ctype fileinfo; do
        "$PHP" -m | grep -qix "$m" || die "PHP module $m is missing: turn it on in hPanel → PHP configuration"
    done
    if grep -qE '^DB_CONNECTION="?mysql' "$settings"; then
        "$PHP" -m | grep -qix pdo_mysql || die "PHP module pdo_mysql is missing"
    fi

    # the web folders must be there (hPanel makes them) and hold no real assets/, warehouse/ or db/ folder
    roots=()
    for r in $DOCROOTS; do
        [[ "$r" = /* ]] || r=$HOME/$r
        [ -d "$r" ] || die "web folder $r does not exist: check HOSTINGER_DOCROOTS (laravel/HOSTINGER.md)"
        for l in assets warehouse db; do
            [ ! -e "$r/$l" ] || [ -L "$r/$l" ] || die "$r/$l is a real folder: move it away first"
        done
        roots+=("$r")
    done

    # .env (only this script writes it) and the shared storage
    { grep -v '^DEPLOY_' "$settings"
      echo "STATS_DB=\"$SHARED/data/current/statistics.db\""
      echo "STATS_EXTRAS=\"$SHARED/data/current/extras.json\""
      echo "STATS_ADMIN_FILES=\"$SHARED/data/current/admin\""
      echo "STATS_ASSETS=\"$REL/public/assets\""
      if grep -qE '^DB_CONNECTION="?sqlite' "$settings"; then echo "DB_DATABASE=\"$SHARED/app.sqlite\""; fi
    } > "$SHARED/.env.tmp.$$"
    if grep -qE '^DB_CONNECTION="?sqlite' "$settings"; then touch "$SHARED/app.sqlite"; fi
    chmod 600 "$SHARED/.env.tmp.$$"
    mv -f "$SHARED/.env.tmp.$$" "$SHARED/.env"
    [ ! -e "$REL/storage" ] || rm -r -- "$REL/storage"
    ln -s "$SHARED/storage" "$REL/storage"
    ln -sfn "$SHARED/.env" "$REL/.env"
    mkdir -p "$REL/bootstrap/cache"
    # the test copy reads the live site's data: its data/current follows the live one (a link to that link)
    from=$(get DEPLOY_DATA_FROM)
    if [ -n "$from" ]; then
        [[ "$from" = /* ]] || from=$HOME/$from
        swap_link "$from" "$SHARED/data/current"
    fi

    cd "$REL"
    say "PHP $("$PHP" -r 'echo PHP_VERSION;')"
    "$PHP" artisan migrate --force --no-interaction
    "$PHP" artisan config:cache
    "$PHP" artisan route:cache
    "$PHP" artisan view:cache

    # live: each web folder's index.php now starts this release
    for r in "${roots[@]}"; do
        for f in default.php index.html index.htm; do      # Hostinger's placeholder pages would be shown first
            [ ! -f "$r/$f" ] || { say "moving $r/$f to $SHARED/replaced/"; mv "$r/$f" "$SHARED/replaced/$(basename "$r")-$f.$(date +%s)"; }
        done
        cp "$REL/public/.htaccess" "$r/.htaccess.tmp.$$" && mv -f "$r/.htaccess.tmp.$$" "$r/.htaccess"
        [ ! -f "$REL/public/favicon.ico" ] || { cp "$REL/public/favicon.ico" "$r/favicon.ico.tmp.$$"; mv -f "$r/favicon.ico.tmp.$$" "$r/favicon.ico"; }
        swap_link "$REL/public/assets" "$r/assets"
        swap_link "$SHARED/data/current/warehouse" "$r/warehouse"
        swap_link "$SHARED/data/current/db" "$r/db"
        "$PHP" -r '$app = var_export($argv[1], true); file_put_contents($argv[2], "<?php\n// Written by laravel/deploy/remote.sh: starts the release below (statistics.mv in Laravel).\n"
            . "define(\x27LARAVEL_START\x27, microtime(true));\n\$app_dir = $app;\n"
            . "if (file_exists(\$m = \$app_dir . \x27/storage/framework/maintenance.php\x27)) {\n    require \$m;\n}\n"
            . "require \$app_dir . \x27/vendor/autoload.php\x27;\n\$app = require_once \$app_dir . \x27/bootstrap/app.php\x27;\n"
            . "\$app->handleRequest(Illuminate\\Http\\Request::capture());\n");' "$REL" "$r/index.php.tmp.$$"
        mv -f "$r/index.php.tmp.$$" "$r/index.php"
        say "live in $r"
    done
    swap_link "$REL" "$BASE/current"

    if [ -f "$SHARED/data/current/statistics.db" ]; then
        "$PHP" artisan stats:refreshed
    else
        say "no data yet: run the \"Deploy data\" workflow"
    fi
    if [ "$(get DEPLOY_IMPORT_REPORTS)" = 1 ]; then
        "$PHP" artisan reports:import-github
    fi
    keep_newest "$BASE/releases" 3 "$REL"
    say "release $id is live"

elif [ "$mode" = data ]; then
    DATA=$SHARED/data/$id
    [ -d "$DATA.new" ] || die "nothing uploaded at $DATA.new"
    [ -e "$BASE/current/artisan" ] || die "the app is not deployed yet: run \"Deploy Laravel\" first"
    [ ! -e "$DATA" ] || die "$DATA is there already"
    mv "$DATA.new" "$DATA"
    PHP=${HOSTINGER_PHP:-php}
    "$PHP" -r '$db = new PDO("sqlite:" . $argv[1], null, null, [PDO::SQLITE_ATTR_OPEN_FLAGS => PDO::SQLITE_OPEN_READONLY]);
        $n = (int) $db->query("SELECT COUNT(*) FROM series")->fetchColumn(); if ($n < 1) { exit(1); } echo "[deploy] $n series\n";' \
        "$DATA/statistics.db" || die "the new database can't be read"
    swap_link "$DATA" "$SHARED/data/current"
    cd "$BASE/current"
    "$PHP" artisan stats:refreshed
    keep_newest "$SHARED/data" 2 "$DATA"
    say "data $id is live"
else
    die "usage: remote.sh release|data <id>"
fi
