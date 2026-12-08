#!/bin/bash
set -euo pipefail

APP_DIR="/opt/museum_voice"
cd "$APP_DIR"

python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt

# Lấy Public IPv4 của EC2 qua IMDSv2 để cấu hình BASE_URL cho mã QR
IMDS_TOKEN=$(curl -s -X PUT "http://169.254.169.254/latest/api/token" -H "X-aws-ec2-metadata-token-ttl-seconds: 21600" || true)
PUBLIC_IP=""
if [ -n "$IMDS_TOKEN" ]; then
  PUBLIC_IP=$(curl -s -H "X-aws-ec2-metadata-token: $IMDS_TOKEN" "http://169.254.169.254/latest/meta-data/public-ipv4" || true)
fi

if [ ! -f "$APP_DIR/.env" ]; then
  SECRET_KEY=$(openssl rand -hex 32)
  cat > "$APP_DIR/.env" <<EOF
PORT=8000
BASE_URL=${PUBLIC_IP:+http://$PUBLIC_IP}
ADMIN_USERNAME=admin
ADMIN_PASSWORD=baotang2026
SECRET_KEY=$SECRET_KEY
VIETTEL_API_TOKEN=
EOF
fi

cat > /etc/systemd/system/museum-voice.service <<EOF
[Unit]
Description=Museum Voice Guide (FastAPI)
After=network.target

[Service]
Type=simple
WorkingDirectory=$APP_DIR
EnvironmentFile=$APP_DIR/.env
ExecStart=$APP_DIR/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

cat > /etc/nginx/sites-available/museum_voice <<'EOF'
server {
    listen 80 default_server;
    listen [::]:80 default_server;
    server_name _;

    client_max_body_size 50M;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
EOF

rm -f /etc/nginx/sites-enabled/default
ln -sf /etc/nginx/sites-available/museum_voice /etc/nginx/sites-enabled/museum_voice

systemctl daemon-reload
systemctl enable museum-voice
systemctl restart museum-voice
nginx -t
systemctl restart nginx
