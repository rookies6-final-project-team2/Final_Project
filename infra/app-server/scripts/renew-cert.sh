#!/usr/bin/env bash
# Let's Encrypt IP 인증서(6일, shortlived) 갱신 후 nginx 에 다시 읽힘
#  - systemd 타이머(team02-renew-cert.timer)가 부팅 5분 뒤 · 12시간마다 실행 (README "HTTPS 인증서")
#  - certbot 은 남은 기간이 절반(3일) 아래일 때만 실제로 새로 받으므로 자주 돌려도 발급 한도에 걸리지 않음
#  - EC2 가 며칠 꺼져 있다 켜져 인증서가 만료됐어도 부팅 직후 실행으로 다시 받음
set -euo pipefail
cd "$(dirname "$0")/.."

docker run --rm \
  -v /etc/letsencrypt:/etc/letsencrypt \
  -v /var/lib/letsencrypt:/var/lib/letsencrypt \
  -v "$PWD/certbot-www:/var/www/certbot" \
  certbot/certbot:v5.12.1 renew --webroot -w /var/www/certbot --preferred-profile shortlived --non-interactive

# nginx 가 떠 있을 때만 다시 읽힘 (인증서가 그대로여도 무해)
if docker compose ps --status running --services | grep -qx nginx; then
  docker compose exec -T nginx nginx -s reload
fi
