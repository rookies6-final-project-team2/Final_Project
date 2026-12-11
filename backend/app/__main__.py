"""python -m app 으로 백엔드를 실행한다.

aiomqtt(paho)는 Windows 기본 ProactorEventLoop에서 동작하지 않는다. uvicorn은 --reload 없이
Windows에서 Proactor를 쓰므로 SelectorEventLoop를 직접 지정한다(uvicorn 0.36+ 의 loop 팩토리 지정).

워커는 1개로 고정한다(workers를 주지 않음). 워커가 여럿이면 같은 MQTT_CLIENT_ID로 서로 접속을 끊고,
SSE 재전송 버퍼(3.15)도 프로세스마다 따로 생긴다.
"""

import logging

import uvicorn

from app.config import server_bind


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    host, port = server_bind()
    uvicorn.run(
        "app.main:app",
        host=host,
        port=port,
        loop="asyncio:SelectorEventLoop",
        log_config=None,  # 위 basicConfig 사용
    )


if __name__ == "__main__":
    main()
