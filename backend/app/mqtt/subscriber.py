"""MQTT 구독 루프 (MQTT 메시지 규격서 v0.9 보완 2.2, 4.3).

- 고정 클라이언트 ID + clean_session=false(MQTT 3.1.1)로 접속한다. 백엔드가 꺼져 있던 동안의
  QoS 1 메시지(events)를 브로커가 쌓아 두었다가 다시 접속하면 보내 준다.
- 구독 QoS: detections 0, events·status 1. 0으로 구독하면 events가 쌓이지 않는다.
- 끊기면 3초 간격으로 다시 접속한다.

주의: aiomqtt(paho)는 QoS 1 메시지를 받자마자 브로커에 PUBACK을 보낸다. 받은 뒤 DB에 저장하기 전에
프로세스가 죽으면 그 메시지는 다시 오지 않는다(backend/README.md "알려진 제한").
"""

import asyncio
import logging
import ssl

import aiomqtt

from app.config import MqttSettings
from app.ingest.service import Ingestor
from app.mqtt.publisher import RoiPublisher

log = logging.getLogger(__name__)

SUBSCRIPTIONS = [
    ("cctv/+/detections", 0),
    ("cctv/+/events", 1),
    ("cctv/+/status", 1),
]


def make_client(settings: MqttSettings) -> aiomqtt.Client:
    tls_params = None
    if settings.ca_path:
        # 팀 자체 CA로 브로커 인증서 검증 (인프라 구성도 v0.9 보완 3.5)
        tls_params = aiomqtt.TLSParameters(ca_certs=settings.ca_path, cert_reqs=ssl.CERT_REQUIRED)
    return aiomqtt.Client(
        settings.host,
        settings.port,
        identifier=settings.client_id,
        protocol=aiomqtt.ProtocolVersion.V311,
        clean_session=False,
        username=settings.username,
        password=settings.password,
        tls_params=tls_params,
    )


async def _receive(client: aiomqtt.Client, ingestor: Ingestor) -> None:
    """기존 구독 순서대로 수신 메시지를 저장한다."""
    async for message in client.messages:
        payload = message.payload
        if not isinstance(payload, (bytes, bytearray)):
            payload = str(payload).encode()
        await ingestor.handle(str(message.topic), bytes(payload))


async def _run_connection(
    settings: MqttSettings, ingestor: Ingestor, publisher: RoiPublisher | None,
) -> None:
    """한 연결을 공유하고 재접속 전에 이 연결의 작업을 모두 회수한다."""
    tasks = []
    try:
        async with make_client(settings) as client:
            await client.subscribe(SUBSCRIPTIONS)
            log.info("MQTT 구독 시작 %s:%s client_id=%s", settings.host, settings.port, settings.client_id)
            if publisher is None:
                await _receive(client, ingestor)
                return

            receiver = asyncio.create_task(_receive(client, ingestor))
            sender = asyncio.create_task(publisher.run(client))
            tasks = [receiver, sender]
            try:
                done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            finally:
                # 수신 종료·서버 종료 시 닫히는 연결로 새 발행을 시작하지 않는다.
                sender.cancel()
            if sender in done:
                if sender.cancelled() or sender.exception() is None:
                    log.error("ROI 발행 작업 조기 종료, MQTT 재접속")
                else:
                    log.error("ROI 발행 작업 오류, MQTT 재접속", exc_info=sender.exception())
            if receiver in done:
                receiver.result()
                return

        # 발행 작업만 종료된 경우 먼저 연결을 닫는다. aiomqtt는 이미 PUBACK을 보낸
        # 메시지 큐를 비운 뒤 MqttError를 내므로 진행 중인 events 저장을 취소하지 않는다.
        try:
            await receiver
        except aiomqtt.MqttError:
            pass
    finally:
        for task in tasks:
            if not task.done() and not task.cancelling():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def run_subscriber(
    settings: MqttSettings, ingestor: Ingestor, reconnect_interval: float = 3.0,
    *, publisher: RoiPublisher | None = None,
) -> None:
    """구독과 발행을 같은 client로 실행하고 서버 종료 시 재접속하지 않는다."""
    await ingestor.load_cameras()
    while True:
        try:
            await _run_connection(settings, ingestor, publisher)
        except aiomqtt.MqttError as e:
            log.warning("MQTT 연결 끊김, %.0f초 뒤 재접속: %s", reconnect_interval, e)
        await asyncio.sleep(reconnect_interval)
