import type { AccessReport } from '../../api/content-types.ts'

export function accessStepPresentation(step: AccessReport['steps'][number]) {
  if (step.finding === 'sharing_allows')
    return {
      label: 'Sharing check passed',
      description: 'Observed sharing supports this audience. Service access still needs testing.',
    }
  if (step.finding === 'sharing_blocks')
    return {
      label: 'Sharing restriction',
      description: 'The observed sharing restricts the audience selected for this check.',
    }
  if (step.observed_sharing === 'private')
    return {
      label: 'Private item — review access',
      description:
        'Private sharing does not grant access through groups. Privileged access has not been checked.',
    }
  if (step.observed_sharing === 'shared')
    return {
      label: 'Group access not confirmed',
      description: 'Access through the item’s shared groups was not confirmed for this user.',
    }
  if (step.observed_sharing === 'org')
    return {
      label: 'Organization access not confirmed',
      description: 'The user’s access through this organization could not be confirmed.',
    }
  return {
    label: 'More information needed',
    description: 'This reference could not be fully checked with your account.',
  }
}

export function accessOverview(report: AccessReport) {
  const counts = { passed: 0, restricted: 0, review: 0 }
  for (const step of report.steps) {
    if (step.finding === 'sharing_allows') counts.passed += 1
    else if (step.finding === 'sharing_blocks') counts.restricted += 1
    else counts.review += 1
  }
  const title =
    report.subject?.disabled === true
      ? 'This account is disabled'
      : report.verdict === 'blocked_by_sharing'
        ? 'Sharing needs attention'
        : report.verdict === 'incomplete'
          ? 'Some access checks need review'
          : 'Sharing checks passed'
  return { title, counts }
}
