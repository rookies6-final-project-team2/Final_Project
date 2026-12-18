// 공통 오류 본문 (API 설계서 2.3)
export interface ApiErrorBody {
  error: {
    code: string
    message: string
  }
}
