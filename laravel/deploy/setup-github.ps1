# Fills in the GitHub secrets and variables the Hostinger deploy needs (laravel/HOSTINGER.md, section 4), from your
# Windows computer. Needs the GitHub CLI, once:
#     winget install GitHub.cli
#     gh auth login
# Then, in PowerShell, from the folder you saved this file in:
#     powershell -ExecutionPolicy Bypass -File .\setup-github.ps1
# It asks for each value. Press Enter to keep the value in [brackets], or to skip one you will add later. Secrets are
# typed hidden and handed to gh on stdin, never on a command line. Running it again changes only what you type.

$ErrorActionPreference = 'Continue'      # each step's result is checked below (Windows PowerShell treats ssh's notes as errors)
$Repo = 'mubaahmohamed/statistics-mv'
$OutputEncoding = [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false   # plain UTF-8 to gh

function Fail($msg) { Write-Host "`n$msg" -ForegroundColor Red; exit 1 }
function Ask($label, $default = '') {
    $v = Read-Host ($(if ($default) { "$label [$default]" } else { $label }))
    if ([string]::IsNullOrWhiteSpace($v)) { return $default } else { return $v.Trim() }
}
function AskSecret($label) {
    $s = Read-Host "$label (hidden; Enter to skip)" -AsSecureString
    $b = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($s)
    try { return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($b) } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b) }
}
function SetSecret($name, $value) {
    if ([string]::IsNullOrEmpty($value)) { Write-Host "  skipped secret $name"; return }
    $value | gh secret set $name --repo $Repo
    if ($LASTEXITCODE -ne 0) { Fail "Could not save the secret $name." }
    Write-Host "  saved secret $name" -ForegroundColor Green
}
function SetVar($name, $value) {
    if ([string]::IsNullOrEmpty($value)) { Write-Host "  skipped variable $name"; return }
    gh variable set $name --repo $Repo --body $value
    if ($LASTEXITCODE -ne 0) { Fail "Could not save the variable $name." }
    Write-Host "  saved variable $name" -ForegroundColor Green
}

# 1. the tools
if (-not (Get-Command gh -ErrorAction SilentlyContinue)) { Fail "The GitHub CLI is not installed: run  winget install GitHub.cli  then open a new PowerShell window." }
gh auth status *> $null
if ($LASTEXITCODE -ne 0) { Fail "Sign in to GitHub first: run  gh auth login" }
$have = @(gh secret list --repo $Repo --json name --jq '.[].name' 2>$null)
if ($LASTEXITCODE -ne 0) { Fail "Your GitHub account can't change the settings of $Repo." }
foreach ($t in 'ssh', 'ssh-keyscan') {
    if (-not (Get-Command $t -ErrorAction SilentlyContinue)) { Fail "$t is missing: turn on Windows' OpenSSH Client (Settings > System > Optional features)." }
}

Write-Host "`nstatistics.mv: GitHub settings for the Hostinger deploy`n" -ForegroundColor Cyan

# 2. the values
Write-Host "Hostinger SSH (hPanel > Advanced > SSH access)"
$sshHost = Ask '  IP'
$sshPort = Ask '  Port' '65002'
$sshUser = Ask '  Username (like u816834143)'
$keyFile = Ask '  Private key file' (Join-Path $HOME 'statistics-mv-deploy')
if (-not $sshHost -or -not $sshUser) { Fail "The IP and the username are needed." }
if ($sshPort -notmatch '^\d+$') { Fail "The port is a number, like 65002." }
if (-not (Test-Path $keyFile)) { Fail "There is no file $keyFile (made with ssh-keygen, see HOSTINGER.md section 2)." }
$key = Get-Content -Raw $keyFile
if ($key -notmatch 'PRIVATE KEY') { Fail "$keyFile is not a private key (use the file without .pub)." }

Write-Host "`nMySQL database (hPanel > Databases > MySQL databases)"
$dbName = Ask '  Database name (like u816834143_stats)'
$dbUser = Ask '  Database user (like u816834143_stats)'
$dbPass = AskSecret '  Database password'

Write-Host "`nEmail for sign-in codes (the admin portal emails a code at each sign-in)"
$mailUser = Ask '  Gmail address that sends the codes (Enter to skip)'
$mailPass = AskSecret '  Its Google app password (myaccount.google.com/apppasswords)'

Write-Host "`nOptional: Enter skips; add them later by running this again"
$turnstile = AskSecret '  Turnstile secret key (Cloudflare > Turnstile > the widget)'
$dataToken = AskSecret '  Data-import token (GitHub fine-grained token, this repository, Contents and Actions read and write)'

Write-Host "`nAddresses and web folders"
$siteHost = Ask '  Site address' 'new.statistics.mv'
$adminHost = Ask '  Admin portal address' 'admin-new.statistics.mv'
$docroots = Ask '  Web folders (comma-separated, from your home folder)' 'domains/statistics.mv/public_html/new,domains/statistics.mv/public_html/admin-new'
$noindex = Ask '  Hide it from search engines (1 = yes, 0 = no)' '1'

# 3. the server's own key, so the workflows only ever talk to your server
Write-Host "`nReading the server's key..."
$known = (ssh-keyscan -p $sshPort $sshHost 2>$null) -join "`n"
if (-not $known.Trim()) { Fail "No answer from ${sshHost}:$sshPort. Check the IP and the port." }

# 4. the variables first, so a problem below can't lose them
Write-Host "`nSaving the variables to GitHub ($Repo)..."
SetVar 'HOSTINGER_KNOWN_HOSTS' $known
SetVar 'HOSTINGER_DOCROOTS' $docroots
SetVar 'SITE_HOST' $siteHost
SetVar 'ADMIN_HOST' $adminHost
SetVar 'NOINDEX' $noindex

# 5. does the deploy key sign in? (-n: Windows ssh otherwise waits for the keyboard inside a script)
Write-Host "Trying the deploy key..."
$tmpKnown = New-TemporaryFile
Set-Content -Path $tmpKnown -Value $known -Encoding ascii
$ok = ssh -n -o ConnectTimeout=20 -i $keyFile -p $sshPort -o BatchMode=yes -o "UserKnownHostsFile=$tmpKnown" -o StrictHostKeyChecking=yes "$sshUser@$sshHost" 'echo ok' 2>$null
Remove-Item $tmpKnown
if ($ok -ne 'ok') { Fail "The deploy key could not sign in as $sshUser. Is its .pub added in hPanel > SSH access > SSH keys, and is the key without a passphrase?" }
Write-Host "  the key signs in" -ForegroundColor Green

# 6. the secrets
Write-Host "`nSaving the secrets to GitHub ($Repo)..."
SetSecret 'HOSTINGER_SSH_HOST' $sshHost
SetSecret 'HOSTINGER_SSH_PORT' $sshPort
SetSecret 'HOSTINGER_SSH_USER' $sshUser
SetSecret 'HOSTINGER_SSH_KEY' $key
if ($have -contains 'APP_KEY') {
    Write-Host "  APP_KEY is there already: kept (a new one would make the stored emails unreadable)"
} else {
    $bytes = New-Object byte[] 32
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    SetSecret 'APP_KEY' ('base64:' + [Convert]::ToBase64String($bytes))
}
SetSecret 'DB_DATABASE' $dbName
SetSecret 'DB_USERNAME' $dbUser
SetSecret 'DB_PASSWORD' $dbPass
SetSecret 'TURNSTILE_SECRET' $turnstile
SetSecret 'DATA_IMPORT_TOKEN' $dataToken
SetSecret 'MAIL_USERNAME' $mailUser
SetSecret 'MAIL_PASSWORD' ($mailPass -replace ' ', '')

# the deploy needs the database settings: typed now, or saved on an earlier run
$missing = @()
if (-not $dbName -and -not ($have -contains 'DB_DATABASE')) { $missing += 'database name' }
if (-not $dbUser -and -not ($have -contains 'DB_USERNAME')) { $missing += 'database user' }
if (-not $dbPass -and -not ($have -contains 'DB_PASSWORD')) { $missing += 'database password' }
if ($missing) { Write-Host "`nStill needed before the first deploy: $($missing -join ', '). Run this again when you have them." -ForegroundColor Yellow }

# 7. deploy?
Write-Host ""
if (-not $missing -and (Read-Host 'Start "Deploy Laravel (Hostinger)" now? (y/n)') -eq 'y') {
    gh workflow run deploy-laravel.yml --repo $Repo --ref main
    Write-Host "Started. Follow it at https://github.com/$Repo/actions"
    Write-Host "When it is done, start ""Deploy data (Hostinger)"" there (Run workflow), or:  gh workflow run deploy-data.yml --repo $Repo"
}
Write-Host "`nDone. You can now delete the private key file $keyFile (GitHub has it)." -ForegroundColor Cyan
