#!/usr/bin/env bash
# app-server 에서 Mosquitto 를 띄우기 전에 실행 (처음 1회, 비밀번호·acl·인증서를 바꿨을 때 다시)
#   1. .env 의 비밀번호로 장비별 계정 파일(mosquitto/runtime/passwd)을 만듦 (backend · engine-cam1 · engine-cam2,
#      engine-cam3 · engine-cam4 는 선택: .env 에 비밀번호가 있을 때만)
#   2. mosquitto/acl 을 mosquitto/runtime/acl 로 복사 (저장소 파일은 그대로 두어 git pull 이 막히지 않게)
#   3. runtime/passwd · runtime/acl · certs/server.key 의 주인을 mosquitto 컨테이너 사용자(uid 1883)로, 권한을 600 으로
#      (Mosquitto 2.1 은 다른 사용자 소유이거나 누구나 읽을 수 있는 파일에 경고를 내고, 개인 키를 못 읽으면 기동 실패)
#   4. certs/ca.crt · server.crt 는 644 (root 600 으로 복사돼 오면 mosquitto 가 못 읽고 재시작 반복)
#   sudo 없이 docker 로 처리. 끝나면 docker compose up -d mosquitto (이미 떠 있으면 restart)
# 사용: bash scripts/setup-mosquitto.sh
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f .env ] || { echo ".env 가 없습니다 (cp .env.example .env 후 값 채우기)"; exit 1; }
[ -f certs/server.key ] || { echo "certs/server.key 가 없습니다 (scripts/make-certs.sh 결과를 certs/ 에 넣기)"; exit 1; }
set -a; . ./.env; set +a

: "${MQTT_BACKEND_PASSWORD:?.env 에 MQTT_BACKEND_PASSWORD 가 필요합니다}"
: "${MQTT_ENGINE_CAM1_PASSWORD:?.env 에 MQTT_ENGINE_CAM1_PASSWORD 가 필요합니다}"
: "${MQTT_ENGINE_CAM2_PASSWORD:?.env 에 MQTT_ENGINE_CAM2_PASSWORD 가 필요합니다}"
# cam3 · cam4 는 선택 (비어 있으면 계정을 만들지 않음)
MQTT_ENGINE_CAM3_PASSWORD="${MQTT_ENGINE_CAM3_PASSWORD:-}"
MQTT_ENGINE_CAM4_PASSWORD="${MQTT_ENGINE_CAM4_PASSWORD:-}"

IMAGE=eclipse-mosquitto:2.1.2-alpine
mkdir -p mosquitto/runtime
# Git Bash(PC 확인용)에서 docker -v 경로가 바뀌지 않게. 리눅스 서버에서는 pwd 그대로
export MSYS_NO_PATHCONV=1
HERE="$(pwd -W 2>/dev/null || pwd)"
# 비밀번호는 명령줄이 아니라 환경변수로 넘김 (ps 에 보이지 않게)
docker run --rm -v "$HERE/mosquitto:/work" -v "$HERE/certs:/certs" \
  -e P1="$MQTT_BACKEND_PASSWORD" -e P2="$MQTT_ENGINE_CAM1_PASSWORD" -e P3="$MQTT_ENGINE_CAM2_PASSWORD" \
  -e P4="$MQTT_ENGINE_CAM3_PASSWORD" -e P5="$MQTT_ENGINE_CAM4_PASSWORD" \
  --entrypoint sh "$IMAGE" -c '
    set -e
    umask 077
    rm -f /work/runtime/passwd /work/runtime/acl
    touch /work/runtime/passwd
    mosquitto_passwd -b /work/runtime/passwd backend "$P1"
    mosquitto_passwd -b /work/runtime/passwd engine-cam1 "$P2"
    mosquitto_passwd -b /work/runtime/passwd engine-cam2 "$P3"
    if [ -n "$P4" ]; then mosquitto_passwd -b /work/runtime/passwd engine-cam3 "$P4"; fi
    if [ -n "$P5" ]; then mosquitto_passwd -b /work/runtime/passwd engine-cam4 "$P5"; fi
    cp /work/acl /work/runtime/acl
    chown 1883:1883 /work/runtime/passwd /work/runtime/acl /certs/server.key
    chmod 600 /work/runtime/passwd /work/runtime/acl /certs/server.key
    chmod 644 /certs/ca.crt /certs/server.crt'
echo "완료: mosquitto/runtime/passwd · runtime/acl 생성, 파일 권한 정리"
echo "acl 을 바꿨으면(git pull 포함) 이 스크립트를 다시 실행하고 docker compose restart mosquitto"
