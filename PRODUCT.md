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
The first increment runs on localhost and performs read-only public probes.
Remote access and privileged operations require a later authentication increment.

## Capabilities and Constraints

Full target scope is in docs/Data About Idea/portal-console-full-spec.md.
Implemented capabilities must be distinguished from planned ones. Unknown health
must never be presented as Down or Healthy without evidence. Probe results describe
the Console's network vantage point, not an individual user's access.

## Evidence on Hand

The user supplied the Portal address and version; no credentials or real
performance measurements were provided. Do not invent live operational data.

## Product Principles

- Separate responsibilities from the beginning.
- Explain findings with evidence and actionable context.
- Apply supported changes to the actual ArcGIS deployment.
- Track operations and protect credentials on the backend.
