/**
 * MSW sse() 연결이 닫히면 stop을 한 번 부른다 (예약한 전송 타이머 정리용)
 *
 * request.signal의 abort만으로는 부족하다. 브라우저 mock에서는 EventSource.close()·StrictMode 이중 연결로
 * 스트림이 취소돼도 abort가 오지 않는 경우가 있다. 이때 MSW 2.15.0은 스트림 cancel에서 client.close()를 부르는데,
 * 이미 취소된 스트림이라 내부 종료 표시가 남지 않아 이후 send()마다
 * "Cannot enqueue a chunk into a closed readable stream" 오류를 콘솔에 남긴다
 * 그래서 이 연결의 client.close()도 감싸서 닫히는 순간 stop을 부른다 (핸들러가 직접 close()해도 같음)
 */
export function onSseClose(client: { close: () => void }, request: Request, stop: () => void) {
  let stopped = false
  const once = () => {
    if (stopped) return
    stopped = true
    stop()
  }

  const close = client.close.bind(client)
  client.close = () => {
    once()
    close()
  }
  if (request.signal.aborted) once()
  else request.signal.addEventListener('abort', once, { once: true })
}
