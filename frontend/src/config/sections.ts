import {
  Activity,
  Bell,
  Database,
  FileStack,
  Gauge,
  GitBranch,
  LayoutDashboard,
  ListChecks,
  Logs,
  Settings,
  ShieldCheck,
  Users,
  Workflow,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'

export interface ConsoleSection {
  id: string
  path: string
  title: string
  group: 'Workspace' | 'Administration' | 'Operations'
  description: string
  icon: LucideIcon
  status: 'foundation' | 'read-only' | 'planned'
  capabilities: string[]
}

export const sections: ConsoleSection[] = [
  {
    id: 'overview',
    path: '/',
    title: 'Overview',
    group: 'Workspace',
    description: 'An evidence-first view of your Enterprise environment.',
    icon: LayoutDashboard,
    status: 'foundation',
    capabilities: [],
  },
  {
    id: 'health',
    path: '/health',
    title: 'Health',
    group: 'Workspace',
    description: 'Inspect observed availability and the scope of each check.',
    icon: Activity,
    status: 'foundation',
    capabilities: [],
  },
  {
    id: 'performance',
    path: '/performance',
    title: 'Performance',
    group: 'Workspace',
    description: 'Investigate slow responses across the environment.',
    icon: Gauge,
    status: 'planned',
    capabilities: [
      'Service response times and baselines',
      'Gateway, service, and database evidence',
      'Investigation timelines with recent changes',
    ],
  },
  {
    id: 'access',
    path: '/access',
    title: 'Access investigation',
    group: 'Workspace',
    description: 'Find where a specific person loses access to an application or data source.',
    icon: ShieldCheck,
    status: 'read-only',
    capabilities: [
      'Application and user selection',
      'Sharing, group membership, and dependency checks',
      'Evidence, impact preview, and recheck after a fix',
    ],
  },
  {
    id: 'content',
    path: '/content',
    title: 'Content & apps',
    group: 'Administration',
    description: 'Manage all Portal items and mixed application types.',
    icon: FileStack,
    status: 'read-only',
    capabilities: [
      'Searchable inventory of apps, maps, layers, and files',
      'Item configuration, ownership, and sharing',
      'Validated bulk changes with snapshots',
    ],
  },
  {
    id: 'dependencies',
    path: '/dependencies',
    title: 'Dependencies',
    group: 'Administration',
    description: 'Understand what each item uses and what relies on it.',
    icon: GitBranch,
    status: 'read-only',
    capabilities: [
      'App, map, layer, and service relationships',
      'Reverse lookup and broken references',
      'Impact analysis before changes',
    ],
  },
  {
    id: 'users',
    path: '/users',
    title: 'Users & groups',
    group: 'Administration',
    description: 'Inspect visible accounts, groups, and reported Portal roles.',
    icon: Users,
    status: 'read-only',
    capabilities: [
      'User and group inventory',
      'Membership, privileges, and licenses',
      'Content transfer and protected account operations',
    ],
  },
  {
    id: 'services',
    path: '/services',
    title: 'Servers & services',
    group: 'Administration',
    description: 'Inspect and administer federated servers and their services.',
    icon: Workflow,
    status: 'planned',
    capabilities: [
      'Server and service discovery',
      'Availability, pooling, and service settings',
      'Start, stop, and restart with operation tracking',
    ],
  },
  {
    id: 'datastores',
    path: '/datastores',
    title: 'Data stores',
    group: 'Administration',
    description: 'Check registered data stores and database connections.',
    icon: Database,
    status: 'planned',
    capabilities: [
      'Data store inventory and validation',
      'Database connectivity and read-only metrics',
      'Storage growth, blocking, and query evidence',
    ],
  },
  {
    id: 'practices',
    path: '/practices',
    title: 'Best practices',
    group: 'Operations',
    description: 'Review configuration findings with their evidence and impact.',
    icon: ListChecks,
    status: 'planned',
    capabilities: [
      'Version-aware, documented review rules',
      'Applicable findings with rationale',
      'Configuration drift and improvement history',
    ],
  },
  {
    id: 'logs',
    path: '/logs',
    title: 'Logs & operations',
    group: 'Operations',
    description: 'Follow investigations and administration operations.',
    icon: Logs,
    status: 'planned',
    capabilities: [
      'Unified Portal, Server, and Console logs',
      'Operation steps, errors, and recovery status',
      'Audit history and backup integration',
    ],
  },
  {
    id: 'alerts',
    path: '/alerts',
    title: 'Alerts & incidents',
    group: 'Operations',
    description: 'Surface actionable issues and related incidents.',
    icon: Bell,
    status: 'planned',
    capabilities: [
      'Deduplicated, dependency-aware alerts',
      'Incident timelines and maintenance windows',
      'Notification channels and alert rules',
    ],
  },
  {
    id: 'settings',
    path: '/settings',
    title: 'Settings & security',
    group: 'Operations',
    description: 'Review the Console connection and current operating mode.',
    icon: Settings,
    status: 'foundation',
    capabilities: [],
  },
]
