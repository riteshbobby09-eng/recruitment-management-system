#!/bin/sh
# Optional shared-password gate for testing deployments (runs at container start, before nginx).
#   ACCESS_PASSWORD  set  -> every page and /api call needs sign-in as user "recruiter"
#   ADMIN_PASSWORD   set  -> user "admin" may also change Settings (API keys, Google connection)
# Neither set -> no gate (local docker compose behaves exactly as before).
set -eu
AUTH_DIR=/etc/nginx/auth
mkdir -p "$AUTH_DIR/api"
rm -f "$AUTH_DIR"/*.conf "$AUTH_DIR"/api/*.conf "$AUTH_DIR/htpasswd"

[ -z "${ACCESS_PASSWORD:-}" ] && exit 0

printf 'recruiter:%s\n' "$(openssl passwd -apr1 "$ACCESS_PASSWORD")" > "$AUTH_DIR/htpasswd"
if [ -n "${ADMIN_PASSWORD:-}" ]; then
  printf 'admin:%s\n' "$(openssl passwd -apr1 "$ADMIN_PASSWORD")" >> "$AUTH_DIR/htpasswd"
fi
chmod 644 "$AUTH_DIR/htpasswd"

cat > "$AUTH_DIR/server.conf" <<'EOF'
auth_basic "RMS recruiter testing";
auth_basic_user_file /etc/nginx/auth/htpasswd;

# Tells the web app which shared login is signed in, so Settings is shown only to "admin".
location = /api/whoami {
    default_type application/json;
    add_header Cache-Control "no-store" always;
    return 200 '{"user":"$remote_user"}';
}
EOF

# Testers use the app; only "admin" may change API keys or the Google Calendar connection.
cat > "$AUTH_DIR/api/admin-only.conf" <<'EOF'
set $rms_block "";
if ($request_uri ~ "^/api/(settings/|calendar/(client-secret|disconnect|auth-url))") { set $rms_block "A"; }
if ($remote_user != "admin") { set $rms_block "${rms_block}B"; }
if ($rms_block = "AB") { return 403 '{"detail":"Settings can only be changed by the admin."}'; }
EOF
echo "access-password: gate enabled"
