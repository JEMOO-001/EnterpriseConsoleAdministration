/**
 * A written plan for moving a data source or switching a gateway.
 *
 * This only writes the plan. It never contacts a server, and the Console makes none of
 * these changes itself: they affect live services, so they are done on the server by an
 * administrator, following the plan.
 */

export type MoveKind = 'gateway' | 'data-store'

export interface MoveInput {
  kind: MoveKind
  name: string
  from: string
  to: string
}

export interface PlanStep {
  title: string
  items: string[]
}

export interface MovePlan {
  problems: string[]
  steps: PlanStep[]
}

const SECRET_WORDS = /(password|pwd|secret|token|apikey)\s*=|\/\/[^/\s@]+:[^/\s@]+@/i

function looksSecret(value: string): boolean {
  return SECRET_WORDS.test(value)
}

function httpsHost(value: string): string | null {
  try {
    const url = new URL(value)
    return url.protocol === 'https:' && url.hostname ? url.host : null
  } catch {
    return null
  }
}

export function planProblems(input: MoveInput): string[] {
  const problems: string[] = []
  const name = input.name.trim()
  const from = input.from.trim()
  const to = input.to.trim()
  if (!name) problems.push('Give the thing you are moving a name.')
  if (!from) problems.push('Say where it is now.')
  if (!to) problems.push('Say where it should go.')
  if ([name, from, to].some((value) => value.length > 200))
    problems.push('Keep each answer under 200 characters.')
  if ([name, from, to].some(looksSecret))
    problems.push(
      'Do not type passwords, tokens or connection strings with credentials here. Describe the place instead, for example "database server db2, database gis".',
    )
  if (input.kind === 'gateway' && to && !httpsHost(to))
    problems.push('The new gateway address must be a full https:// address.')
  if (from && to && from.toLowerCase() === to.toLowerCase())
    problems.push('Where it is now and where it should go are the same.')
  return problems
}

export function buildPlan(input: MoveInput): MovePlan {
  const problems = planProblems(input)
  if (problems.length) return { problems, steps: [] }
  const { name, from, to } = {
    name: input.name.trim(),
    from: input.from.trim(),
    to: input.to.trim(),
  }
  if (input.kind === 'gateway') {
    const host = httpsHost(to) ?? to
    return {
      problems: [],
      steps: [
        {
          title: 'Before you start',
          items: [
            `Write down how ${name} is set up now (${from}): its address, certificate, and which sites it forwards to.`,
            `Check that ${host} resolves and presents a certificate that covers the name people will use. The Console can check this once you add ${to} as a gateway in CONSOLE_INVENTORY_TARGETS.`,
            'Tell people when it will happen. Open sessions can end during the switch.',
            'Keep the old gateway running until the new one is confirmed working.',
          ],
        },
        {
          title: 'The switch',
          items: [
            `Set up the new gateway at ${to} and register it with Portal and each ArcGIS Server it fronts.`,
            'Update the Portal and Server web context URLs if the public address changes.',
            'Point the public name (DNS or the load balancer) at the new gateway.',
          ],
        },
        {
          title: 'Check afterwards',
          items: [
            'In the Console, open Servers > Gateways and press Check again. The name, certificate and secure connection should all be healthy.',
            'Sign in through the new address and open a web map and a service.',
            'Look at Logs > Portal & Server logs for new warnings from the first hour.',
          ],
        },
        {
          title: 'If it goes wrong',
          items: [
            `Point the public name back at ${from}. Because the old gateway was kept running, this restores access straight away.`,
            'Revert the web context URLs if you changed them.',
          ],
        },
      ],
    }
  }
  return {
    problems: [],
    steps: [
      {
        title: 'Before you start',
        items: [
          `Write down how ${name} is registered now (${from}) and which services and maps use it. The Console cannot see that link, so check in ArcGIS Server Manager.`,
          `Make sure ${to} holds a complete, current copy of the data, and that the ArcGIS Server account can read it.`,
          'Take a backup, and plan a quiet period. Services that use the data can fail while it moves.',
        ],
      },
      {
        title: 'The move',
        items: [
          `In ArcGIS Server Manager, validate a new data store registration that points at ${to}.`,
          `Register it, then stop and start the services that used ${from} so they pick it up.`,
          'Leave the old registration in place until everything has been checked.',
        ],
      },
      {
        title: 'Check afterwards',
        items: [
          'In the Console, open Servers > Services and press Check again. Every service that used the data should answer normally.',
          'Open a few maps and apps that use it and confirm the data draws and can be queried.',
          'Look at Logs > Portal & Server logs for new errors.',
        ],
      },
      {
        title: 'If it goes wrong',
        items: [
          `Switch the services back to the old registration (${from}) and restart them.`,
          'Only remove the old registration after a full day without problems.',
        ],
      },
    ],
  }
}

export function planAsText(input: MoveInput, plan: MovePlan): string {
  const heading =
    input.kind === 'gateway'
      ? `Switch gateway: ${input.name.trim()}`
      : `Move data source: ${input.name.trim()}`
  const body = plan.steps.map(
    (step) => `${step.title}\n${step.items.map((item) => `  - ${item}`).join('\n')}`,
  )
  return [heading, `From: ${input.from.trim()}`, `To: ${input.to.trim()}`, '', ...body].join('\n')
}
