import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Card, Tag } from './kit'

interface Intent {
  words: string[]
  to: string
  answer: string
}

// Phrase matching only: free, offline, no data leaves this machine, and it only points to a page.
const INTENTS: Intent[] = [
  {
    words: ['cannot see', "can't see", 'cant see', 'access', 'reach', 'open map', 'who can'],
    to: '/sharing/connections',
    answer: 'Check who can reach an item: pick the person, then the item.',
  },
  {
    words: ['share', 'give access', 'add to group'],
    to: '/sharing/share',
    answer: 'Share an item with a group. You see Before and After first.',
  },
  {
    words: ['problem', 'broken', 'down', 'error', 'alert', 'incident'],
    to: '/problems',
    answer: 'See what needs you now, worst first.',
  },
  {
    words: ['slow', 'cpu', 'memory', 'disk', 'performance', 'usage'],
    to: '/monitoring',
    answer: 'See usage and slow spots.',
  },
  { words: ['log', 'logs'], to: '/logs/portal', answer: 'Read Portal and server logs.' },
  {
    words: ['user', 'users', 'person', 'people', 'group', 'role'],
    to: '/people/users',
    answer: 'Look up people, groups and roles.',
  },
  {
    words: ['server', 'machine', 'certificate', 'gateway', 'database'],
    to: '/servers/overview',
    answer: 'See servers and data stores.',
  },
  {
    words: ['setup', 'address', 'url', 'connect', 'sign in', 'login'],
    to: '/settings/connections',
    answer: 'Set the Portal address or sign in.',
  },
]

function matchIntent(text: string): Intent | null {
  const q = text.toLowerCase()
  let best: { intent: Intent; score: number } | null = null
  for (const intent of INTENTS) {
    const score = intent.words.filter((word) => q.includes(word)).length
    if (score > 0 && (!best || score > best.score)) best = { intent, score }
  }
  return best?.intent ?? null
}

export function AssistantCard() {
  const [text, setText] = useState('')
  const found = text.trim().length > 2 ? matchIntent(text) : null
  return (
    <Card tone="lav">
      <h2 style={{ marginTop: 0 }}>Ask in your own words</h2>
      <p className="j-muted">
        <Tag tone="ok">free</Tag> Works offline by matching phrases. It only points you to the right
        page and never changes anything. A smarter AI option is off and not set up.
      </p>
      <input
        className="j-input"
        aria-label="Ask"
        placeholder="For example: can Sam open the flood map"
        value={text}
        onChange={(e) => setText(e.currentTarget.value)}
      />
      {found ? (
        <p>
          {found.answer}{' '}
          <Link className="j-btn" to={found.to}>
            Go there
          </Link>
        </p>
      ) : text.trim().length > 2 ? (
        <p className="j-muted">No match. Try words like access, problem, logs, users or server.</p>
      ) : null}
    </Card>
  )
}
