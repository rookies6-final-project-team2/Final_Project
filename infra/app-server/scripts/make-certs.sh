#!/usr/bin/env bash
# MQTT 브로커용 팀 자체 CA 와 서버 인증서를 만든다 (인프라 구성도 v0.9 보완 3.5)
#   - 개인 PC(Git Bash)나 서버 어디서든 실행 가능 (openssl 필요. Git for Windows 에 포함)
#   - 결과: certs/ca.crt · certs/server.crt · certs/server.key  → app-server 에 둠
#           certs/ca.crt 는 팀 GPU 서버 엔진에도 복사 (ENGINE_MQTT_CA_PATH)
#   - CA 개인 키(ca-private/ca.key)는 저장소에 올리지 않고 PC(또는 팀 보관소)에만 보관. 인증서를 다시 만들 때 재사용
#     (1차 테스트 CA 키는 README 2단계대로 PC 의 ca-private/ca.key 로 옮겨 둠)
#   - CA_DIR 로 CA 폴더를 바꿀 수 있음. PC 에서 미리 확인할 때는 CA_DIR=ca-check 로 임시 CA 를 써서 실제 CA 와 섞이지 않게 함
# 사용: bash scripts/make-certs.sh [app-server 사설 IP]   (기본 10.0.1.10)
# 서버 인증서 SAN: DNS mosquitto(같은 compose 의 backend), IP 10.8.0.1(터널, 팀 GPU 서버 엔진), app-server 사설 IP(예비 gpu-server)
set -euo pipefail
export MSYS_NO_PATHCONV=1   # Git Bash 가 -subj "/CN=..." 를 Windows 경로로 바꾸지 않게

PRIVATE_IP="${1:-10.0.1.10}"
TUNNEL_IP="10.8.0.1"
DAYS=400                    # 프로젝트 기간(~2027-02)보다 넉넉하게
cd "$(dirname "$0")/.."
CA_DIR=${CA_DIR:-ca-private}
mkdir -p certs "$CA_DIR"
chmod 700 "$CA_DIR"

# 1. CA (이미 있으면 재사용)
if [ ! -f "$CA_DIR/ca.key" ]; then
  openssl genrsa -out "$CA_DIR/ca.key" 4096
  openssl req -x509 -new -key "$CA_DIR/ca.key" -sha256 -days "$DAYS" \
    -subj "/CN=team2 MQTT CA" -out certs/ca.crt
  echo "CA 를 새로 만들었습니다 ($CA_DIR/ca.key 는 PC 에만 보관)"
elif [ ! -f certs/ca.crt ]; then
  echo "$CA_DIR/ca.key 는 있는데 certs/ca.crt 가 없습니다. 원래 ca.crt 를 certs/ 에 넣고 다시 실행하세요"; exit 1
fi

# 2. 서버 키 · 인증서 (SAN 포함)
openssl genrsa -out certs/server.key 2048
openssl req -new -key certs/server.key -subj "/CN=mosquitto" -out certs/server.csr
cat > certs/server.ext <<EXT
basicConstraints=CA:FALSE
keyUsage=digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectAltName=DNS:mosquitto,IP:${TUNNEL_IP},IP:${PRIVATE_IP}
EXT
openssl x509 -req -in certs/server.csr -CA certs/ca.crt -CAkey "$CA_DIR/ca.key" -CAcreateserial \
  -out certs/server.crt -days "$DAYS" -sha256 -extfile certs/server.ext
rm -f certs/server.csr certs/server.ext certs/ca.srl "$CA_DIR/ca.srl"

# mosquitto 컨테이너 사용자(uid 1883)가 읽을 수 있게 (server.key 주인은 서버에서 setup-mosquitto.sh 가 바꿈)
chmod 644 certs/ca.crt certs/server.crt
chmod 600 certs/server.key

echo
openssl x509 -in certs/server.crt -noout -subject -enddate -ext subjectAltName
echo "완료: certs/ca.crt, certs/server.crt, certs/server.key"
