import { StyleSheet, View } from 'react-native'
import { useDispatches } from '../../hooks/useDispatches'
import { apiErrorMessage } from '../../lib/apiErrorMessage'
import { kstDate } from '../../lib/time'
import type { Dispatch } from '../../types/dispatch'
import AppText from '../AppText'
import Button from '../Button'
import Notice from '../Notice'
import CompletedDispatchCard from './CompletedDispatchCard'
import DispatchList from './DispatchList'

/** 처리 완료 탭. 발송 날짜별로 묶고 [더 보기]로 이어서 불러온다 (화면설계서 M-01 8~10번) */
export default function CompletedDispatches() {
  const query = useDispatches('COMPLETED')
  const { error, isFetchNextPageError, isFetching, isFetchingNextPage, hasNextPage, fetchNextPage } =
    query

  return (
    <DispatchList query={query} emptyMessage="처리 완료한 출동이 없습니다.">
      {(dispatches) => (
        <>
          {groupBySentDate(dispatches).map(([date, items]) => (
            <View key={date} style={styles.group}>
              <AppText variant="labelBold" color="mute" accessibilityRole="header">
                {dateLabel(date)}
              </AppText>
              {items.map((dispatch) => (
                <CompletedDispatchCard key={dispatch.dispatch_id} dispatch={dispatch} />
              ))}
            </View>
          ))}
          {isFetchNextPageError && error !== null && <Notice message={apiErrorMessage(error)} />}
          {hasNextPage && (
            <Button
              label={isFetchingNextPage ? '불러오는 중…' : '더 보기'}
              kind="outline"
              size="small"
              disabled={isFetching}
              onPress={() => fetchNextPage()}
              style={styles.more}
            />
          )}
        </>
      )}
    </DispatchList>
  )
}

/** 발송 최신순으로 오므로 날짜도 처음 나온 순서가 최신순이다 */
function groupBySentDate(dispatches: Dispatch[]): [string, Dispatch[]][] {
  const groups = new Map<string, Dispatch[]>()
  for (const dispatch of dispatches) {
    const date = kstDate(dispatch.sent_at)
    const group = groups.get(date)
    if (group) group.push(dispatch)
    else groups.set(date, [dispatch])
  }
  return [...groups]
}

/** "YYYY-MM-DD" → "MM-DD". 오늘은 앞에 "오늘 · "을 붙인다 */
function dateLabel(date: string): string {
  const monthDay = date.slice(5)
  return date === kstDate(Date.now()) ? `오늘 · ${monthDay}` : monthDay
}

const styles = StyleSheet.create({
  group: { gap: 10 },
  more: { alignSelf: 'center', minWidth: 100 },
})
