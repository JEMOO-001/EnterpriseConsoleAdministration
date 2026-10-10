import type { NativeSetting } from '../../api/log-settings'

export function nativeSettingText(setting: NativeSetting<string | number>, unit = '') {
  if (setting.state === 'not_applicable') return 'Not applicable'
  if (setting.state === 'missing') return 'Unknown (not reported)'
  if (setting.state === 'invalid') return 'Unknown (invalid reported value)'
  return `${setting.value}${unit ? ` ${unit}` : ''}`
}
