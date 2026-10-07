export interface AuthIdentity {
  username: string
  full_name: string
  role: string
  org_id: string | null
}

export interface AuthStatus {
  state: 'anonymous' | 'authenticated' | 'expired'
  context_id: string
  csrf_token: string
  portal_url: string
  identity: AuthIdentity | null
  expires_at: string | null
  idle_timeout_minutes: number
}
