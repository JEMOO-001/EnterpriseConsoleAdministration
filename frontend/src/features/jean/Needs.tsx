import type { ReactNode } from 'react'
import { Link, Outlet } from 'react-router-dom'
import { useConsoleSession } from '../auth/session-context'
import { can, type Capability } from './access-model'
import { Card } from './kit'

/** Route guard: shows the page only to people whose Portal role allows it. */
export function Needs({ capability }: { capability: Capability }) {
  const session = useConsoleSession()
  const identity = session.status?.identity
  if (can(identity, capability)) return <Outlet />
  return (
    <Card tone="sand">
      <h2 style={{ marginTop: 0 }}>Not available for your Portal role</h2>
      {identity ? (
        <p>
          This page follows your ArcGIS Enterprise role, and yours does not include it. A Portal
          administrator can change that in Portal.
        </p>
      ) : (
        <p>
          <Link to="/signin">Sign in</Link> with an account whose Portal role includes this page.
        </p>
      )}
    </Card>
  )
}

/** Show a button or control only when this person's Portal role allows that change. */
export function Can({ change, children }: { change: string; children: ReactNode }) {
  const identity = useConsoleSession().status?.identity
  return can(identity, `people:${change}`) ? <>{children}</> : null
}
