import { ApiError } from '../api/client'

const OFFLINE = '인터넷에 연결되어 있지 않습니다.'
const TEMPORARY = '일시적인 오류가 발생했습니다. 다시 시도하십시오.'

/** 서버의 답을 받지 못하면 인터넷 안내를, 서버가 오류로 답하면 fallback을 보여 준다 (화면설계서 6장) */
export function apiErrorMessage(error: Error, fallback: string = TEMPORARY): string {
  return error instanceof ApiError ? fallback : OFFLINE
}
