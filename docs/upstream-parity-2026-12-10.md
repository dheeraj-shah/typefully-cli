# Typefully capability review: 2026-12-10

Reviewed main `657806084f4983b9f0e9caa4dc50e88a456000a4` and
[maintenance draft #22](https://github.com/dheeraj-shah/typefully-cli/pull/22)
at `fedda4fc49a96c2146c8f17ecffcec0cd2cb57c9`, with green exact-head CI before
this review. PRs #15 and #18 are merged; the five engagement routes are on the
draft branch, not the released CLI.

## Public contract

Compared all 29 method/path pairs across 19 paths and all 22 bundled request
components against the embedded [official OpenAPI spec](https://typefully.com/docs/api).
The bundled components match exactly. The canonical contract digest is unchanged:
`869675a7fe5eb550db1574b192e107c7774f36b1f206e12d3faf59d564cf7f2c`.
This covers parameters, request fields, responses, permissions documented in the
schema and deprecation flags. The [operation and field matrix](upstream-parity-2026-11-26.md)
and [December 3 planning and tag updates](upstream-parity-2026-12-03.md) still apply.

- Dedicated commands and offline coverage: user and accounts, draft lifecycle,
  queues, tags, LinkedIn organization resolution, media and alt text, draft
  comments, and the five engagement operations in this draft.
- Raw draft create/update: all seven platform keys and supported per-post
  options, nullable metadata, explicit false, empty lists, and marker controls
  remain covered. Raw support does not imply a dedicated flag or platform eligibility.
- Checked limit/offset and repeated tags, existing list and JSON output shapes,
  429 user/social-set details, comment errors, and asynchronous publish states.
  No new documented migration or API-supported gap was found.
- [Product changelog](https://typefully.com/changelog) and
  [official agent script](https://github.com/typefully/agent-skills/blob/main/skills/typefully/scripts/typefully.js)
  do not establish a public write contract for polls, a mention lookup, or
  webhook management. Existing Substack media and text fields are supported;
  live platform rules and engagement ID equivalence remain unverified.
- Legacy analytics and follower analytics, content filtering, threadify,
  auto-retweet, and auto-plug still lack a verified public contract. Keep
  existing behavior without advertising new support.

## MCP and monitoring

The [official MCP guide](https://support.typefully.com/en/articles/13128440-typefully-mcp-server)
describes draft and queue management, accounts, tags and media. The server
returned 401 without credentials. The historical 24-tool inventory and MCP-side
`confirm_publish` choice are not a current inventory or REST fields. Engagement
exposure and other MCP-only changes could not be verified. No credentials or
live Typefully tools were used.

[Scheduled monitor run #72](https://github.com/dheeraj-shah/typefully-cli/actions/runs/47922163071)
passed and [issue #28](https://github.com/dheeraj-shah/typefully-cli/issues/28)
reported API docs text only. The old page snapshot was unavailable, so the exact
prose change is not known. Monitor reports now explicitly distinguish verified
unchanged schema from changed docs text, without dismissing prose changes or
hiding a failed fetch. Schedules, permissions, alert deduplication and release
triggers are unchanged.
