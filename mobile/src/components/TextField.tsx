import { useState, type Ref } from 'react'
import { StyleSheet, TextInput, View, type TextInputInstance, type TextInputProps } from 'react-native'
import { colors } from '../theme/colors'
import { textVariants } from '../theme/typography'
import AppText from './AppText'

interface TextFieldProps extends Omit<TextInputProps, 'ref' | 'style' | 'onFocus' | 'onBlur'> {
  label: string
  /** 값이 잘못되었을 때 테두리를 빨강으로 표시한다. 이유는 화면에서 글로 따로 알린다 */
  invalid?: boolean
  ref?: Ref<TextInputInstance>
}

/** 이름표가 위에 붙는 한 줄 입력칸 */
export default function TextField({ label, invalid = false, ...input }: TextFieldProps) {
  const [isFocused, setIsFocused] = useState(false)
  return (
    <View style={styles.field}>
      <AppText variant="label" color="mute">
        {label}
      </AppText>
      <TextInput
        {...input}
        accessibilityLabel={label}
        placeholderTextColor={colors.mute}
        selectionColor={colors.mute}
        cursorColor={colors.ivory}
        onFocus={() => setIsFocused(true)}
        onBlur={() => setIsFocused(false)}
        style={[styles.input, isFocused && styles.focused, invalid && styles.invalid]}
      />
    </View>
  )
}

const styles = StyleSheet.create({
  field: { gap: 8 },
  input: {
    ...textVariants.input,
    minHeight: 50,
    paddingHorizontal: 14,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: colors.fieldLine,
    backgroundColor: colors.raised,
    color: colors.ivory,
  },
  focused: { borderColor: colors.ivory },
  invalid: { borderColor: colors.red },
})
