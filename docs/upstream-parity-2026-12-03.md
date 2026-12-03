# Typefully capability review: 2026-12-03

Cloud review of release 0.5.1 on main `657806084f4983b9f0e9caa4dc50e88a456000a4` and the sole open [maintenance draft #22](https://github.com/dheeraj-shah/typefully-cli/pull/22). PR #15 and #18 are merged. The preceding draft head `7da9a41fc488669ecd0c0a42f3c9c07a7f6a3eca` passed [CI #64](https://github.com/dheeraj-shah/typefully-cli/actions/runs/45765093028).

- [Official public API](https://typefully.com/docs/api): verified all 29 method/path pairs across 19 paths, parameters, seven platform keys, request schemas, and response status sets. All 22 bundled request components match. Canonical contract SHA-256 remains `869675a7fe5eb550db1574b192e107c7774f36b1f206e12d3faf59d564cf7f2c`.
- The [November 26 operation and field matrix](upstream-parity-2026-11-26.md) remains the detailed matrix, with the two CLI changes below. Kept API pagination and the CLI's established output shapes, HTTP error envelopes, and partial-failure exit code unchanged. No schema migration or public API deprecation was identified.
- The [official MCP guide](https://support.typefully.com/en/articles/13128440-typefully-mcp-server) still describes drafts, queues, tags, media, and connected accounts. A credential-free MCP initialization returned HTTP 401. The historical 24 authenticated tools and MCP-only `confirm_publish` remain historical evidence, not a current inventory. In particular, MCP exposure of the five engagement operations is unverified. No MCP tools invoked.
- Checked the [changelog](https://typefully.com/changelog) and official agent script. Product support for polls, Substack mentions/video and expanded X media does not establish extra endpoint support. Existing raw schemas cover documented per-post fields, media IDs, nullable metadata, and all seven platform keys. No writable poll, mention-lookup, or webhook-subscription management contract was verified.
- Legacy analytics, follower analytics, draft content-filtering, threadify, auto-retweet and auto-plug remain unverified against the current documented contract. Do not assume live publishing, engagement ID equivalence, network eligibility, or account permissions from mocked tests.

## Verified CLI gaps fixed

- `thread --plan ISO|next` sets `plan_at` without setting `publish_at`. It uses the configured timezone like draft planning and rejects combining planning with scheduling. Convenience planning commands reject the documented invalid `now` value before authentication. Raw request input already enforced the contract.
- Draft/create, thread, update, and batch now enforce the documented 10-tag cap before creating tags or writing an oversized draft. Existing tag aliases count by authoritative slug, and new names are matched case-insensitively during preflight. Invalid batch entries do not block valid entries or create tags that only the rejected entries requested. Raw draft payload validation already enforces the cap.

## Monitor and validation

All five configured public sources passed in a fresh temporary cache. The repository's November 30 scheduled monitor run #70 succeeded. No schedule, workflow permissions, dependencies, or release changes. Local checks: 554 Python tests, 28 mocked Node tests, CI Ruff selection, and whitespace checks. No changes to live Typefully content, account settings, media, authentication, or publishing.
