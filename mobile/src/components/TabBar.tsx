import { Pressable, StyleSheet, View } from 'react-native'
import { colors } from '../theme/colors'
import AppText from './AppText'

interface TabBarProps<Key extends string> {
  tabs: readonly { key: Key; label: string; /** 0이면 배지를 숨긴다 */ count?: number }[]
  selected: Key
  onSelect: (key: Key) => void
}

/** 머리글 아래 탭. 고른 탭은 글자색과 밑줄로 구분한다 */
export default function TabBar<Key extends string>({ tabs, selected, onSelect }: TabBarProps<Key>) {
  return (
    <View accessibilityRole="tablist" style={styles.row}>
      {tabs.map(({ key, label, count = 0 }) => {
        const isSelected = key === selected
        return (
          <Pressable
            key={key}
            accessibilityRole="tab"
            accessibilityLabel={count > 0 ? `${label}, ${count}건` : label}
            accessibilityState={{ selected: isSelected }}
            onPress={() => onSelect(key)}
            style={[styles.tab, isSelected && styles.selected]}
          >
            <AppText variant="bodyBold" color={isSelected ? 'ivory' : 'mute'}>
              {label}
            </AppText>
            {count > 0 && (
              <View style={styles.badge}>
                <AppText variant="chip">{count}</AppText>
              </View>
            )}
          </Pressable>
        )
      })}
    </View>
  )
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row' },
  tab: {
    flex: 1,
    minHeight: 48,
    flexDirection: 'row',
    gap: 8,
    alignItems: 'center',
    justifyContent: 'center',
    borderBottomWidth: 2,
    borderBottomColor: 'transparent',
  },
  badge: {
    paddingHorizontal: 8,
    paddingVertical: 1,
    borderRadius: 999,
    backgroundColor: colors.redFill,
  },
  selected: { borderBottomColor: colors.ivory },
})
