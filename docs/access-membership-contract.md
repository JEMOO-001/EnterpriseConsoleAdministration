# Membership evidence in Access Investigation

Roadmap step 3 extends the existing sharing-prerequisite report. The selected
username is an investigation subject, while every Portal request uses the
operator's own Console session. Effective access remains untested.

## Evidence sources and identity

- The [user resource](https://developers.arcgis.com/rest/users-groups-and-items/user/)
  reports groups that the profile's user belongs to. A validated profile whose
  username matches the selected subject supplies positive reported membership
  evidence. Group role classification can still be unknown: a nested
  `userMembership` may describe the calling operator.
- The [item groups resource](https://developers.arcgis.com/rest/users-groups-and-items/groups/)
  lists only item groups visible to the caller. Its `admin`, `member`, and `other`
  buckets describe the caller. Their group IDs can be compared with the selected
  user's reported groups; the bucket names cannot establish subject membership.
- [Portal Self](https://developers.arcgis.com/rest/users-groups-and-items/portal-self/)
  supplies the connected Enterprise organization ID. An exact reported match
  with the subject's organization supports the organization-sharing prerequisite.
  Item ownership and public sharing remain separate positive prerequisites.

An explicit subject membership of `none` conflicts with its presence in a profile
group list; that group must not establish a positive match. Unavailable, missing,
empty, conflicting, or truncated evidence must never establish effective denial.
Private sharing for a different owner is insufficient to conclude access denial:
administrative privileges and other authorization paths are outside this report.

## Report and UI contract

The report adds a subject summary (observation state, reported enabled/disabled
state, organization, bounded group count, timestamp, and limitations). Each
reference can include matching groups, group-evidence availability, and a
truncation flag. Matching groups link to their existing group inspection page;
the subject links to exact user inspection when a profile was observed.

A disabled account is an account-state issue, not a sharing restriction. It
prevents the overall prerequisite report from presenting a consistent result,
while each observed sharing prerequisite keeps its actual evidence. Account
enabled does not prove that a user can sign in or use a service.

Anonymous inspections retain their public-sharing behavior and do not read the
directory. Signed-in enrichment is request-scoped, uses the shared transport
limits, and must propagate credential rejection rather than report it as an
ordinary visibility gap. No external reference URLs are fetched.

Profile memberships retain the existing first-100 bound; after deduplication and
conflict exclusion the summary counts usable memberships. Each item's visible
sharing retains at most 100 unique groups across the three buckets. The evidence
phase has a 15-second budget including shared request-gate queue time, in addition
to the existing 20-second graph budget. Pending reads are cancelled, finished
facts remain visible, and an ended session withholds the whole response.

`sharing_consistent` describes the observed sharing prerequisites only. If every
reference is public or owned, unavailable profile evidence does not invalidate
those sharing facts; the subject still explicitly says unavailable. A reported
disabled account or evidence timeout makes the overall report incomplete.

## Verification boundary

Acceptance requires actual session-scoped joins, bounded/cancellable reads,
safe failures with partial dependency evidence, and synthetic browser inspection
of matching, unavailable, disabled, and anonymous states. The implementation
status and security execution report record the completed checks. These source
references do not establish live behavior at the configured Portal; valid
credentials and real private item/group examples are still required for that.
