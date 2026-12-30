import { useMutation, useQueryClient } from '@tanstack/react-query'
import { completeDispatch } from '../api/dispatches'

/** D-04 처리 완료. 실패해도 그사이 상태가 바뀌었을 수 있어 목록과 상세를 다시 조회한다 (화면설계서 6장) */
export function useCompleteDispatch() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: completeDispatch,
    // 다시 조회할 때까지 기다려, 끝난 출동이 진행 중으로 잠깐 보이지 않게 한다
    onSettled: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: ['dispatches'] }),
        queryClient.invalidateQueries({ queryKey: ['event'] }),
      ]),
  })
}
