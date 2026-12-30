from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncConnection
from sqlalchemy import func
from app.db.models import Operator
from app.clock import now_ms
from app.config import SessionSettings

async def get_operator_by_login_id(conn:AsyncConnection, login_id:str)->dict[str,Any] | None:
    stmt=select(Operator.user_id,Operator.login_id,Operator.password_hash,Operator.name,Operator.role).where(Operator.login_id==login_id)
    result=await conn.execute(stmt)
    user=result.mappings().one_or_none()
    if user is None:
        return None
    return dict(user)
async def create_session(conn:AsyncConnection, user_id:str, session_id_hash:str, setting:SessionSettings)->bool:
    created_at=now_ms()
    expires_at=created_at+setting.idle_timeout_ms
    stmt=update(Operator).where(Operator.user_id==user_id).values(session_id_hash=session_id_hash,
                                                                  session_created_at=created_at,
                                                                  session_expires_at=expires_at).returning(Operator.user_id)
    result=await conn.execute(stmt)
    updated_user_id=result.scalar_one_or_none()
    return updated_user_id is not None

async def get_operator_by_session_hash(conn: AsyncConnection, session_id_hash: str, setting: SessionSettings)->dict[str, Any] | None:
    current_time=now_ms()
    stmt=select(Operator.user_id,Operator.name,Operator.role).where(Operator.session_id_hash==session_id_hash, 
                                                                    Operator.session_expires_at>current_time,
                                                                    (Operator.session_created_at+setting.absolute_timeout_ms)>current_time)
    result= await conn.execute(stmt)
    user=result.mappings().one_or_none()
    if user is None:
        return None
    return dict(user)


async def clear_session(conn:AsyncConnection, session_id_hash:str)->bool:
    stmt=update(Operator).where(Operator.session_id_hash==session_id_hash).values(session_id_hash=None,
                                                                                  session_created_at=None,
                                                                                  session_expires_at=None).returning(Operator.user_id)
    result=await conn.execute(stmt)
    cleared_user_id=result.scalar_one_or_none()
    return cleared_user_id is not None

async def renew_session(conn:AsyncConnection,session_id_hash:str,setting:SessionSettings)->bool:
    current_time=now_ms()
    idle_expires_at=current_time+setting.idle_timeout_ms
    absolute_expires_at=Operator.session_created_at+setting.absolute_timeout_ms
    new_expires_at=func.least(idle_expires_at,absolute_expires_at)
    stmt=update(Operator).where(Operator.session_id_hash==session_id_hash,
                                Operator.session_expires_at>current_time,
                                absolute_expires_at>current_time).values(session_expires_at=new_expires_at).returning(Operator.user_id)
    result=await conn.execute(stmt)
    renewed_user_id=result.scalar_one_or_none()
    return renewed_user_id is not None