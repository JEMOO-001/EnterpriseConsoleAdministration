export const invalidLoggingSelection =
  'The saved logging selection is invalid. Close this selection and open a valid saved action.'

export function selectLoggingView(
  sources: readonly string[],
  preferred: string,
  params: URLSearchParams,
) {
  const actions = params.getAll('loggingAction')
  const aliases = params.getAll('loggingSource')
  const hasSavedSelection = actions.length !== 0 || aliases.length !== 0
  const validSavedSelection =
    actions.length === 1 &&
    aliases.length === 1 &&
    /^[a-f0-9]{32}$/.test(actions[0]) &&
    /^(Portal|[a-z][a-z0-9_-]{0,47})$/.test(aliases[0])
  const settingsSource =
    (validSavedSelection && sources.includes(aliases[0]) ? aliases[0] : undefined) ??
    (sources.includes(preferred) ? preferred : sources[0]) ??
    ''
  const invalid = hasSavedSelection && !validSavedSelection
  return {
    settingsSource,
    source: invalid ? '' : validSavedSelection ? aliases[0] : settingsSource,
    actionId: validSavedSelection ? actions[0] : '',
    readOnly: validSavedSelection && !sources.includes(aliases[0]),
    invalid,
  }
}
