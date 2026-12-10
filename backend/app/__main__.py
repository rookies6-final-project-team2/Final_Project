"""python -m app 으로 백엔드를 실행한다.

aiomqtt(paho)는 Windows 기본 ProactorEventLoop에서 동작하지 않는다. uvicorn은 --reload 없이
Windows에서 Proactor를 쓰므로 SelectorEventLoop를 직접 지정한다(uvicorn 0.36+ 의 loop 팩토리 지정).
"""

import logging

import uvicorn


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    uvicorn.run(
        "app.main:app",
        # 3.14는 이 PC에서만 실행. 컨테이너화(별도 이슈)에서 주소를 다시 정한다
        host="127.0.0.1",
        port=8000,
        loop="asyncio:SelectorEventLoop",
        log_config=None,  # 위 basicConfig 사용
    )


if __name__ == "__main__":
    main()
