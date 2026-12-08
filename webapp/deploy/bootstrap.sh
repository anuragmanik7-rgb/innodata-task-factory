#!/bin/bash
# tfactory live: VM bootstrap for Ubuntu 24.04 on Google Compute Engine.
# Runs as root at every boot (instance metadata "startup-script"); idempotent. Re-run by hand after a push:
#   sudo google_metadata_script_runner startup
# Instance metadata: tf-domain (e.g. 34-100-187-21.sslip.io; HTTPS by Caddy), tf-budget (USD cap for live jobs),
# tf-repo-url, tf-branch. The Claude API key is NOT here: the app reads it from Secret Manager
# (secret "anthropic-api-key") with the VM's service account.
set -euo pipefail
exec >>/var/log/tfactory-bootstrap.log 2>&1
echo "=== bootstrap $(date -Is)"
MD=http://metadata.google.internal/computeMetadata/v1
attr() { curl -fs -H "Metadata-Flavor: Google" "$MD/instance/attributes/$1" || true; }
PROJECT=$(curl -fs -H "Metadata-Flavor: Google" "$MD/project/project-id")
DOMAIN=$(attr tf-domain)
BUDGET=$(attr tf-budget); BUDGET=${BUDGET:-40}
REPO_URL=$(attr tf-repo-url); REPO_URL=${REPO_URL:-https://github.com/anuragmanik7-rgb/innodata-task-factory.git}
BRANCH=$(attr tf-branch); BRANCH=${BRANCH:-main}
ROOT=/srv/tfactory

if [ ! -f /var/lib/tfactory-packages ]; then
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -q
  apt-get install -yq ca-certificates curl git gnupg python3-venv python3-pip debian-keyring debian-archive-keyring apt-transport-https
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  echo "deb [arch=amd64 signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release; echo "$VERSION_CODENAME") stable" \
    >/etc/apt/sources.list.d/docker.list
  curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/gpg.key | gpg --dearmor --yes -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt >/etc/apt/sources.list.d/caddy-stable.list
  apt-get update -q
  apt-get install -yq docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin caddy
  id tfactory >/dev/null 2>&1 || useradd -m -s /bin/bash tfactory
  usermod -aG docker tfactory
  if [ ! -f /swapfile ]; then fallocate -l 8G /swapfile && chmod 600 /swapfile && mkswap /swapfile; fi
  grep -q swapfile /etc/fstab || echo "/swapfile none swap sw 0 0" >>/etc/fstab
  touch /var/lib/tfactory-packages
fi
swapon -a || true
mkdir -p "$ROOT" && chown tfactory:tfactory "$ROOT"

sudo -u tfactory -H bash -s <<EOF
set -euo pipefail
cd $ROOT
if [ -d repo/.git ]; then
  git -C repo fetch -q origin $BRANCH && git -C repo checkout -q -B $BRANCH origin/$BRANCH
else
  git clone -q -b $BRANCH $REPO_URL repo
fi
if [ ! -d click-src/.git ]; then git clone -q https://github.com/pallets/click click-src; fi
git -C click-src checkout -q cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
# the mining stage's upstream-name filter reads origin/main: pin it to the commit of the recorded run
git -C click-src update-ref refs/remotes/origin/main 08b803cf32ceb2ae6a772c62d5da42757a897d44
[ -x venv/bin/python ] || python3 -m venv venv
venv/bin/python -m pip install -q --upgrade pip
venv/bin/python -m pip install -q -e repo
mkdir -p data
EOF

if [ ! -f "$ROOT/repo/webapp/server.py" ]; then echo "webapp/server.py not in the repository yet"; exit 0; fi

cat >/etc/systemd/system/tfactory-web.service <<EOF
[Unit]
Description=tfactory live web app
After=network-online.target docker.service
Wants=network-online.target

[Service]
User=tfactory
Group=tfactory
SupplementaryGroups=docker
WorkingDirectory=$ROOT
Environment=TF_REPO=$ROOT/repo
Environment=TF_DATA=$ROOT/data
Environment=TF_CLICK=$ROOT/click-src
Environment=TF_PYTHON=$ROOT/venv/bin/python
Environment=TF_HOST=127.0.0.1
Environment=TF_PORT=8080
Environment=TF_GCP_PROJECT=$PROJECT
Environment=TF_SITE_BUDGET_USD=$BUDGET
ExecStart=$ROOT/venv/bin/python $ROOT/repo/webapp/server.py
Restart=always
RestartSec=5
KillMode=mixed
TimeoutStopSec=30

[Install]
WantedBy=multi-user.target
EOF

if [ -n "$DOMAIN" ]; then SITE="$DOMAIN"; else SITE=":80"; fi
cat >/etc/caddy/Caddyfile <<EOF
$SITE {
	encode gzip
	reverse_proxy 127.0.0.1:8080
}
EOF

# Keep the site up: systemd restarts Caddy, the app and Docker whenever they exit and never gives up, and a
# watchdog timer restarts a process that is still running but no longer answers.
for svc in caddy tfactory-web docker; do mkdir -p "/etc/systemd/system/$svc.service.d"; done
printf '[Unit]\nStartLimitIntervalSec=0\n\n[Service]\nRestart=always\nRestartSec=5\n' >/etc/systemd/system/caddy.service.d/restart.conf
printf '[Unit]\nStartLimitIntervalSec=0\n' >/etc/systemd/system/tfactory-web.service.d/nolimit.conf
printf '[Unit]\nStartLimitIntervalSec=0\n' >/etc/systemd/system/docker.service.d/nolimit.conf
echo "DOMAIN=$DOMAIN" >/etc/default/tfactory-watchdog
cat >/usr/local/bin/tfactory-watchdog.sh <<'WD'
#!/bin/sh
# Keeps the live site answering. Runs every minute from tfactory-watchdog.timer.
# App hung for 3 checks in a row -> restart tfactory-web. App fine but the Caddy front failing twice -> restart caddy.
[ -f /etc/default/tfactory-watchdog ] && . /etc/default/tfactory-watchdog
STATE=/run/tfactory-watchdog
mkdir -p "$STATE"
bump() { n=$(( $(cat "$STATE/$1" 2>/dev/null || echo 0) + 1 )); echo "$n" > "$STATE/$1"; echo "$n"; }
if [ -n "$DOMAIN" ]; then front="--resolve $DOMAIN:443:127.0.0.1 https://$DOMAIN/"; else front="http://127.0.0.1/"; fi
if curl -fsS -m 15 -o /dev/null http://127.0.0.1:8080/; then
  echo 0 > "$STATE/app"
  if curl -fsS -m 15 -o /dev/null $front; then
    echo 0 > "$STATE/front"
  elif [ "$(bump front)" -ge 2 ]; then
    logger -t tfactory-watchdog "site front not answering, restarting caddy"
    systemctl restart caddy; echo 0 > "$STATE/front"
  fi
elif [ "$(bump app)" -ge 3 ]; then
  logger -t tfactory-watchdog "web app not answering for 3 checks, restarting tfactory-web"
  systemctl restart tfactory-web; echo 0 > "$STATE/app"
fi
WD
chmod 755 /usr/local/bin/tfactory-watchdog.sh
cat >/etc/systemd/system/tfactory-watchdog.service <<'WD'
[Unit]
Description=tfactory live site health check

[Service]
Type=oneshot
ExecStart=/usr/local/bin/tfactory-watchdog.sh
WD
cat >/etc/systemd/system/tfactory-watchdog.timer <<'WD'
[Unit]
Description=Run the tfactory live site health check every minute

[Timer]
OnBootSec=2min
OnUnitActiveSec=1min
AccuracySec=10s

[Install]
WantedBy=timers.target
WD

systemctl daemon-reload
systemctl enable docker caddy tfactory-web >/dev/null
systemctl enable --now tfactory-watchdog.timer >/dev/null
systemctl restart tfactory-web
systemctl reload caddy || systemctl restart caddy
echo "=== bootstrap done $(date -Is)"
