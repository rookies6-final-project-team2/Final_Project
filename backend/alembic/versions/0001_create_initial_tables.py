"""테이블 5개와 조회 인덱스 생성 (데이터베이스 설계서 v0.7 보완 2026-12-10, 2장·4장)

Revision ID: 0001
Revises: 

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0001'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """cameras, operators, detection_frames, dispatches, events와 인덱스 11개 생성."""
    op.create_table('cameras',
    sa.Column('camera_id', sa.Text(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('site', sa.Text(), nullable=False),
    sa.Column('is_ir', sa.Boolean(), nullable=False),
    sa.Column('stream_path', sa.Text(), nullable=False),
    sa.Column('roi_config', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('engine_status', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.CheckConstraint("camera_id ~ '^[a-z0-9-]+$'", name=op.f('ck_cameras_camera_id_format')),
    sa.PrimaryKeyConstraint('camera_id', name=op.f('pk_cameras'))
    )
    op.create_table('operators',
    sa.Column('user_id', sa.Text(), nullable=False),
    sa.Column('login_id', sa.Text(), nullable=False),
    sa.Column('password_hash', sa.Text(), nullable=True),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('role', sa.Text(), nullable=False),
    sa.Column('push_token', sa.Text(), nullable=True),
    sa.PrimaryKeyConstraint('user_id', name=op.f('pk_operators')),
    sa.UniqueConstraint('login_id', name=op.f('uq_operators_login_id'))
    )
    op.create_table('detection_frames',
    sa.Column('camera_id', sa.Text(), nullable=False),
    sa.Column('engine_run_id', sa.Uuid(), nullable=False),
    sa.Column('frame_seq', sa.Integer(), nullable=False),
    sa.Column('ts', sa.BigInteger(), nullable=False),
    sa.Column('recv_ts', sa.BigInteger(), nullable=False),
    sa.Column('ts_source', sa.Text(), nullable=False),
    sa.Column('width', sa.Integer(), nullable=False),
    sa.Column('height', sa.Integer(), nullable=False),
    sa.Column('objects', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['camera_id'], ['cameras.camera_id'], name=op.f('fk_detection_frames_camera_id_cameras')),
    sa.PrimaryKeyConstraint('camera_id', 'engine_run_id', 'frame_seq', name=op.f('pk_detection_frames'))
    )
    op.create_index(op.f('ix_detection_frames_camera_id_ts'), 'detection_frames', ['camera_id', 'ts'], unique=False)
    op.create_index(op.f('ix_detection_frames_recv_ts'), 'detection_frames', ['recv_ts'], unique=False)
    op.create_table('dispatches',
    sa.Column('dispatch_id', sa.Text(), nullable=False),
    sa.Column('reviewed_by', sa.Text(), nullable=False),
    sa.Column('reviewed_at', sa.BigInteger(), nullable=False),
    sa.Column('dispatch_status', sa.Text(), nullable=False),
    sa.Column('assigned_responder_id', sa.Text(), nullable=True),
    sa.Column('assigned_at', sa.BigInteger(), nullable=True),
    sa.Column('sent_at', sa.BigInteger(), nullable=True),
    sa.Column('completed_at', sa.BigInteger(), nullable=True),
    sa.Column('appearance_status', sa.Text(), nullable=True),
    sa.Column('updated_at', sa.BigInteger(), nullable=False),
    sa.ForeignKeyConstraint(['assigned_responder_id'], ['operators.user_id'], name=op.f('fk_dispatches_assigned_responder_id_operators')),
    sa.ForeignKeyConstraint(['reviewed_by'], ['operators.user_id'], name=op.f('fk_dispatches_reviewed_by_operators')),
    sa.PrimaryKeyConstraint('dispatch_id', name=op.f('pk_dispatches'))
    )
    op.create_index(op.f('ix_dispatches_assigned_responder_id_dispatch_status'), 'dispatches', ['assigned_responder_id', 'dispatch_status'], unique=False)
    op.create_index(op.f('ix_dispatches_dispatch_status_reviewed_at'), 'dispatches', ['dispatch_status', 'reviewed_at'], unique=False)
    op.create_table('events',
    sa.Column('event_id', sa.Uuid(), nullable=False),
    sa.Column('camera_id', sa.Text(), nullable=False),
    sa.Column('track_id', sa.Integer(), nullable=False),
    sa.Column('roi_id', sa.Text(), nullable=False),
    sa.Column('type', sa.Text(), nullable=False),
    sa.Column('state', sa.Text(), nullable=False),
    sa.Column('last_seq', sa.Integer(), nullable=False),
    sa.Column('entered_at', sa.BigInteger(), nullable=False),
    sa.Column('started_at', sa.BigInteger(), nullable=False),
    sa.Column('last_event_ts', sa.BigInteger(), nullable=False),
    sa.Column('ended_at', sa.BigInteger(), nullable=True),
    sa.Column('end_reason', sa.Text(), nullable=True),
    sa.Column('rule', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('vlm_input', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('quick_status', sa.Text(), nullable=False),
    sa.Column('quick_result', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('appearance', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('operator_label', sa.Text(), nullable=True),
    sa.Column('false_positive_type', sa.Text(), nullable=True),
    sa.Column('label_memo', sa.Text(), nullable=True),
    sa.Column('labeled_by', sa.Text(), nullable=True),
    sa.Column('labeled_at', sa.BigInteger(), nullable=True),
    sa.Column('priority', sa.Text(), server_default=sa.text("'NORMAL'"), nullable=False),
    sa.Column('clip_status', sa.Text(), nullable=True),
    sa.Column('clip_result', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('reviewed_by', sa.Text(), nullable=True),
    sa.Column('reviewed_at', sa.BigInteger(), nullable=True),
    sa.Column('dispatch_id', sa.Text(), nullable=True),
    sa.Column('updated_at', sa.BigInteger(), nullable=False),
    sa.Column('target_track', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.CheckConstraint("(operator_label IS NOT DISTINCT FROM 'FALSE_POSITIVE') = (false_positive_type IS NOT NULL)", name=op.f('ck_events_false_positive_type_iff_label')),
    sa.ForeignKeyConstraint(['camera_id'], ['cameras.camera_id'], name=op.f('fk_events_camera_id_cameras')),
    sa.ForeignKeyConstraint(['dispatch_id'], ['dispatches.dispatch_id'], name=op.f('fk_events_dispatch_id_dispatches')),
    sa.ForeignKeyConstraint(['labeled_by'], ['operators.user_id'], name=op.f('fk_events_labeled_by_operators')),
    sa.ForeignKeyConstraint(['reviewed_by'], ['operators.user_id'], name=op.f('fk_events_reviewed_by_operators')),
    sa.PrimaryKeyConstraint('event_id', name=op.f('pk_events'))
    )
    op.create_index(op.f('ix_events_camera_id_started_at_event_id'), 'events', ['camera_id', 'started_at', 'event_id'], unique=False)
    op.create_index(op.f('ix_events_dispatch_id'), 'events', ['dispatch_id'], unique=False)
    op.create_index(op.f('ix_events_operator_label_labeled_at'), 'events', ['operator_label', 'labeled_at'], unique=False)
    op.create_index(op.f('ix_events_operator_label_started_at'), 'events', ['operator_label', 'started_at'], unique=False)
    op.create_index(op.f('ix_events_priority_started_at_event_id'), 'events', ['priority', 'started_at', 'event_id'], unique=False)
    op.create_index(op.f('ix_events_started_at_event_id'), 'events', ['started_at', 'event_id'], unique=False)
    op.create_index(op.f('ix_events_updated_at_event_id'), 'events', ['updated_at', 'event_id'], unique=False)


def downgrade() -> None:
    """생성 역순으로 삭제."""
    op.drop_index(op.f('ix_events_updated_at_event_id'), table_name='events')
    op.drop_index(op.f('ix_events_started_at_event_id'), table_name='events')
    op.drop_index(op.f('ix_events_priority_started_at_event_id'), table_name='events')
    op.drop_index(op.f('ix_events_operator_label_started_at'), table_name='events')
    op.drop_index(op.f('ix_events_operator_label_labeled_at'), table_name='events')
    op.drop_index(op.f('ix_events_dispatch_id'), table_name='events')
    op.drop_index(op.f('ix_events_camera_id_started_at_event_id'), table_name='events')
    op.drop_table('events')
    op.drop_index(op.f('ix_dispatches_dispatch_status_reviewed_at'), table_name='dispatches')
    op.drop_index(op.f('ix_dispatches_assigned_responder_id_dispatch_status'), table_name='dispatches')
    op.drop_table('dispatches')
    op.drop_index(op.f('ix_detection_frames_recv_ts'), table_name='detection_frames')
    op.drop_index(op.f('ix_detection_frames_camera_id_ts'), table_name='detection_frames')
    op.drop_table('detection_frames')
    op.drop_table('operators')
    op.drop_table('cameras')
