"""DB 테이블 정의. 기준: 데이터베이스 설계서 v0.7 보완 (2026-12-08).

- 시각은 UTC epoch 밀리초 BIGINT. DB 기본값 없이 앱이 넣는다.
- 열거값은 모두 문자열(TEXT)이고 DB CHECK를 두지 않는다. 허용 목록은 Pydantic에서 검증한다.
  MQTT에서 오는 값(type, state, end_reason, ts_source)은 모르는 값도 저장한다(MQTT 규격서 1.4).
- DB CHECK는 두 개만 둔다(설계서 1장, 12/10): cameras.camera_id 형식,
  false_positive_type 조건(operator_label이 FALSE_POSITIVE일 때만 값이 있고 그때는 필수).
"""

import uuid

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    PrimaryKeyConstraint,
    Text,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

class Camera(Base):
    """2.1 cameras 카메라와 ROI"""

    __tablename__ = "cameras"
    __table_args__ = (
        # MQTT 규격서 1.1: camera_id는 [a-z0-9-]+ (MediaMTX 경로 이름)
        CheckConstraint(r"camera_id ~ '^[a-z0-9-]+$'", name="camera_id_format"),
    )

    camera_id: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    site: Mapped[str] = mapped_column(Text, nullable=False)
    is_ir: Mapped[bool] = mapped_column(Boolean, nullable=False)
    stream_path: Mapped[str] = mapped_column(Text, nullable=False)
    roi_config: Mapped[dict | None] = mapped_column(JSONB)
    engine_status: Mapped[dict | None] = mapped_column(JSONB)


class DetectionFrame(Base):
    """2.2 detection_frames 프레임별 검출 (보관 5일, recv_ts 기준. 12/17 6시간 → 5일)"""

    __tablename__ = "detection_frames"
    __table_args__ = (
        PrimaryKeyConstraint("camera_id", "engine_run_id", "frame_seq"),
        # 카메라별 재생 범위의 박스 조회
        Index(None, "camera_id", "ts"),
        # recv_ts 기준 5일이 지난 행 주기 삭제
        Index(None, "recv_ts"),
    )

    camera_id: Mapped[str] = mapped_column(Text, ForeignKey("cameras.camera_id"))
    engine_run_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    frame_seq: Mapped[int] = mapped_column(Integer)
    ts: Mapped[int] = mapped_column(BigInteger, nullable=False)
    recv_ts: Mapped[int] = mapped_column(BigInteger, nullable=False)
    ts_source: Mapped[str] = mapped_column(Text, nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    objects: Mapped[list] = mapped_column(JSONB, nullable=False)


class Operator(Base):
    """2.3 operators 관제·출동 요원"""

    __tablename__ = "operators"
    # 값은 백엔드가 발급하는 UUID v4 문자열 (12/10 확정)
    user_id: Mapped[str] = mapped_column(Text, primary_key=True)
    login_id: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    # OPERATOR는 필수, RESPONDER는 로그인 방식 미정이라 DB에서는 null 허용
    password_hash: Mapped[str | None] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    push_token: Mapped[str | None] = mapped_column(Text)
    session_id_hash: Mapped[str | None]=mapped_column(Text,nullable=True,unique=True)
    session_created_at: Mapped[int | None]=mapped_column(BigInteger,nullable=True)
    session_expires_at: Mapped[int | None]=mapped_column(BigInteger,nullable=True)


class Dispatch(Base):
    """2.4 dispatches 출동(여러 이벤트를 한 번에 출동)"""

    __tablename__ = "dispatches"
    __table_args__ = (
        # 배치·발송 대기 조회
        Index(None, "dispatch_status", "reviewed_at"),
        # 요원별 미완료 출동 조회
        Index(None, "assigned_responder_id", "dispatch_status"),
    )

    # 값은 백엔드가 출동 확정 때 발급하는 UUID v4 문자열 (12/10 확정)
    dispatch_id: Mapped[str] = mapped_column(Text, primary_key=True)
    reviewed_by: Mapped[str] = mapped_column(
        Text, ForeignKey("operators.user_id"), nullable=False
    )
    reviewed_at: Mapped[int] = mapped_column(BigInteger, nullable=False)
    dispatch_status: Mapped[str] = mapped_column(Text, nullable=False)
    assigned_responder_id: Mapped[str | None] = mapped_column(
        Text, ForeignKey("operators.user_id")
    )
    assigned_at: Mapped[int | None] = mapped_column(BigInteger)
    sent_at: Mapped[int | None] = mapped_column(BigInteger)
    completed_at: Mapped[int | None] = mapped_column(BigInteger)
    appearance_status: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[int] = mapped_column(BigInteger, nullable=False)


class Event(Base):
    """2.5 events 이벤트별 탐지·판정·관제 판단"""

    __tablename__ = "events"
    __table_args__ = (
        # false_positive_type은 operator_label이 FALSE_POSITIVE일 때만 값이 있고, 그때는 필수.
        # operator_label이 NULL이어도 비교 결과가 NULL이 되지 않게 IS NOT DISTINCT FROM을 쓴다.
        CheckConstraint(
            "(operator_label IS NOT DISTINCT FROM 'FALSE_POSITIVE')"
            " = (false_positive_type IS NOT NULL)",
            name="false_positive_type_iff_label",
        ),
        # 카메라별 목록과 브라우저 묶음 표시
        Index(None, "camera_id", "started_at", "event_id"),
        # 전체 목록 조회(최신순·과거순)
        Index(None, "started_at", "event_id"),
        # 검토 대기 목록의 우선순위 정렬
        Index(None, "priority", "started_at", "event_id"),
        # 재연결 후 변경분 조회
        Index(None, "updated_at", "event_id"),
        # 출동별 이벤트 조회
        Index(None, "dispatch_id"),
        # 관제 라벨 목록 조회(API L-02)
        Index(None, "operator_label", "labeled_at"),
        Index(None, "operator_label", "started_at"),
    )

    event_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    camera_id: Mapped[str] = mapped_column(
        Text, ForeignKey("cameras.camera_id"), nullable=False
    )
    track_id: Mapped[int] = mapped_column(Integer, nullable=False)
    roi_id: Mapped[str] = mapped_column(Text, nullable=False)
    type: Mapped[str] = mapped_column(Text, nullable=False)
    state: Mapped[str] = mapped_column(Text, nullable=False)
    last_seq: Mapped[int] = mapped_column(Integer, nullable=False)
    entered_at: Mapped[int] = mapped_column(BigInteger, nullable=False)
    started_at: Mapped[int] = mapped_column(BigInteger, nullable=False)
    last_event_ts: Mapped[int] = mapped_column(BigInteger, nullable=False)
    ended_at: Mapped[int | None] = mapped_column(BigInteger)
    end_reason: Mapped[str | None] = mapped_column(Text)
    rule: Mapped[dict] = mapped_column(JSONB, nullable=False)
    vlm_input: Mapped[dict | None] = mapped_column(JSONB)
    quick_status: Mapped[str] = mapped_column(Text, nullable=False)
    quick_result: Mapped[dict | None] = mapped_column(JSONB)
    appearance: Mapped[dict | None] = mapped_column(JSONB)
    operator_label: Mapped[str | None] = mapped_column(Text)
    false_positive_type: Mapped[str | None] = mapped_column(Text)
    label_memo: Mapped[str | None] = mapped_column(Text)
    labeled_by: Mapped[str | None] = mapped_column(Text, ForeignKey("operators.user_id"))
    labeled_at: Mapped[int | None] = mapped_column(BigInteger)
    priority: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'NORMAL'")
    )
    clip_status: Mapped[str | None] = mapped_column(Text)
    # 재판단을 켜면 시도별 배열이라 dict | list
    clip_result: Mapped[dict | list | None] = mapped_column(JSONB)
    reviewed_by: Mapped[str | None] = mapped_column(Text, ForeignKey("operators.user_id"))
    reviewed_at: Mapped[int | None] = mapped_column(BigInteger)
    dispatch_id: Mapped[str | None] = mapped_column(
        Text, ForeignKey("dispatches.dispatch_id")
    )
    updated_at: Mapped[int] = mapped_column(BigInteger, nullable=False)
    target_track: Mapped[list | None] = mapped_column(JSONB)
