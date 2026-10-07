# Portal Console

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

User-approved: FastAPI backend and React + TypeScript + Vite frontend.
Database and durable worker implementations remain open decisions.

## Users

ArcGIS Enterprise administrators investigating and managing an existing 11.4
deployment. Mixed app types are part of the scope.

## Product Purpose

Unify administration, health, performance diagnosis, access investigation, and
content dependencies across the entire Enterprise environment.

## Operating Context

Portal: https://portal.example.com/portal. Target OS: Windows.
The current increments run on localhost and provide read-only health probes,
content search, dependency evidence, and sharing prerequisites. Content calls use
anonymous visibility or an optional backend-only Portal identity. Remote access
and privileged operations require a later Console authentication increment.

## Capabilities and Constraints

Full target scope is in docs/Data About Idea/portal-console-full-spec.md.
Implemented capabilities must be distinguished from planned ones. Unknown health
must never be presented as Down or Healthy without evidence. Probe results describe
the Console's network vantage point, not an individual user's access.
Content search is indexed and identity-scoped. Dependency extraction covers common
item-data references with explicit bounds; external URLs are recorded but never
contacted. Access reports do not establish effective access for a named user.

## Evidence on Hand

The user supplied the Portal address and version; no credentials or real
performance measurements were provided. Do not invent live operational data.
Live anonymous search returned zero visible indexed items. UI inspection of mixed
app paths uses an isolated fixture explicitly labeled as synthetic data.

## Product Principles

- Separate responsibilities from the beginning.
- Explain findings with evidence and actionable context.
- Apply supported changes to the actual ArcGIS deployment.
- Track operations and protect credentials on the backend.
