import asyncio
import uuid
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from app.config import database_url
from app.db.models import Operator
from app.security import hash_password, generate_password

def input_operator_info()->str:
    while True:
        name=input("이름: ").strip()
        if not name or len(name)>50 or name.isdigit():
            print('이름을 다시 입력하세요.')
            continue
        return name

def select_role()->str:
    while True:
        print("사용자의 역할을 선택해주세요.")
        print("1. 관제요원")
        print("2. 출동요원")
        choice = input("역할 번호 입력: ").strip()
        if choice=='1':
            return 'OPERATOR'
        elif choice=='2':
            return 'RESPONDER'
            
        else:
            print("역할을 다시 선택해주세요")
            continue
        
async def generate_login_id(conn:AsyncConnection, role:str)->str:
    if role=="OPERATOR":
        prefix="operator"
    elif role=="RESPONDER":
        prefix="responder"
    else:
        raise ValueError("유효하지 않은 사용자 역할입니다.")
        
    stmt=select(Operator.login_id).where(Operator.login_id.startswith(prefix))
    result=await conn.execute(stmt)
    login_ids=result.scalars().all()
    numbers=[]
    for login_id in login_ids:
        suffix=login_id.removeprefix(prefix)
        if suffix.isdecimal():
            numbers.append(int(suffix))
    next_number=max(numbers,default=0)+1
    return prefix+f"{next_number:03d}"

async def create_operator(conn:AsyncConnection, name: str, role: str, password: str)->str:
    user_id=str(uuid.uuid4())
    password_hash=hash_password(password)
    for _ in range(10):
        login_id=await generate_login_id(conn,role)
        stmt=insert(Operator).values(user_id=user_id,
                                     login_id=login_id,
                                     password_hash=password_hash,
                                     name=name,
                                     role=role).on_conflict_do_nothing(index_elements=[Operator.login_id]).returning(Operator.login_id)        
        result=await conn.execute(stmt)
        created_login_id=result.scalar_one_or_none()
        if created_login_id is not None:
            return created_login_id
        
    raise RuntimeError("아이디 중복으로 계정 생성 최대 시도 횟수를 초과했습니다.")    
    
    
async def main()->None:
    name=input_operator_info()
    role=select_role()
    password=generate_password()
    engine=create_async_engine(database_url())
    try:
        async with engine.begin() as conn:
            login_id = await create_operator(conn,name,role,password)
    finally:
        await engine.dispose()
        
    print("=======계정 생성 완료=======")
    print()
    print(f"사용자 이름: {name}")
    print(f"사용자 역할: {role}")
    print(f"로그인 아이디: {login_id}")
    print(f"비밀번호: {password}")
    print("비밀번호는 최초 발급 시에만 확인 가능합니다.")


if __name__ == "__main__":
    asyncio.run(main())
        
        
        
    
    
