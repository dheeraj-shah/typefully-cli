"""Typefully API client. Thin HTTP wrapper over the v2 API."""

from __future__ import annotations

import re
import sys
import time

import httpx

from typefully_cli.exceptions import AccountError, APIError, TypefullyError
from typefully_cli.validation import DRAFT_TAG_COUNT_ERROR, DRAFT_TAG_LIMIT, validate_length


def _rate_limit_info(headers: httpx.Headers) -> dict:
    """Retain only documented, bounded diagnostics; never copy raw headers."""
    info = {}
    for scope, header in (("user", "User"), ("social_set", "SocialSet")):
        values = {}
        for suffix, name in (("Limit", "limit"), ("Remaining", "remaining"), ("Reset", "reset")):
            value = headers.get(f"X-RateLimit-{header}-{suffix}", "").strip()
            if re.fullmatch(r"[0-9]{1,18}", value):
                values[name] = int(value)
        if scope == "social_set":
            resource = headers.get("X-RateLimit-SocialSet-Resource", "").strip()
            if re.fullmatch(r"[a-z][a-z0-9_-]{0,24}\.[a-z][a-z0-9_-]{0,24}", resource):
                values["resource"] = resource
        if values:
            info[scope] = values
    return info


class TypefullyClient:
    BASE_URL = "https://api.typefully.com/v2"
    RATE_LIMIT_DELAY = 0.3

    def __init__(self, api_key: str, base_url: str | None = None, debug: bool = False):
        self._client = httpx.Client(
            base_url=base_url or self.BASE_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            timeout=30.0,
            follow_redirects=True,
        )
        self._social_sets_cache: list[dict] | None = None
        self._debug = debug

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> TypefullyClient:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    # --- Core request ---

    def _request(self, method: str, path: str, **kwargs: object) -> dict | None:
        if self._debug:
            params = kwargs.get("params", "")
            sys.stderr.write(f"[DEBUG] {method} {path} {params}\n")
        try:
            resp = self._client.request(method, path, **kwargs)
        except httpx.TimeoutException:
            raise APIError(0, "Request timed out")
        except httpx.HTTPError as e:
            raise APIError(0, f"Network error: {e}")
        if self._debug:
            sys.stderr.write(f"[DEBUG] {resp.status_code} ({resp.elapsed.total_seconds():.2f}s)\n")
        if resp.status_code == 204:
            return None
        if not resp.is_success:
            rate_limit = _rate_limit_info(resp.headers) if resp.status_code == 429 else None
            raise APIError(resp.status_code, resp.text, rate_limit=rate_limit)
        try:
            return resp.json()
        except (ValueError, KeyError):
            raise APIError(resp.status_code, "Invalid JSON response")

    # --- Account resolution ---

    def get_social_sets(self) -> list[dict]:
        if self._social_sets_cache is not None:
            return self._social_sets_cache
        results = []
        offset = 0
        while True:
            params = {"limit": 50}
            if offset:
                params["offset"] = offset
            data = self._request("GET", "/social-sets", params=params) or {}
            page = data.get("results", [])
            results.extend(page)
            if len(page) < 50:
                break
            offset += len(page)
        self._social_sets_cache = results
        return self._social_sets_cache

    def resolve_account(self, name_or_id: str | None, config_default: str = "") -> int:
        """Resolve account to social_set_id.

        Priority: name_or_id arg > config_default.
        Matches: exact numeric ID > case-insensitive username > case-insensitive name.
        """
        value = name_or_id or config_default
        if not value:
            raise AccountError()

        sets = self.get_social_sets()
        if not sets:
            raise AccountError(
                "No social sets found for this API key",
                hint="Check your Typefully account has connected social profiles",
            )

        # Try exact numeric ID
        try:
            numeric_id = int(value)
            for s in sets:
                if s.get("id") == numeric_id:
                    return numeric_id
        except ValueError:
            pass

        # Case-insensitive username match
        lower = value.lower()
        for s in sets:
            if s.get("username", "").lower() == lower:
                return s["id"]

        # Case-insensitive name match
        for s in sets:
            if s.get("name", "").lower() == lower:
                return s["id"]

        available = ", ".join(
            s.get("username") or s.get("name", str(s.get("id", "?"))) for s in sets
        )
        raise AccountError(
            f"Account '{value}' not found",
            hint=f"Available accounts: {available}",
        )

    # --- User ---

    def me(self) -> dict:
        return self._request("GET", "/me") or {}

    # --- Social sets ---

    def get_social_set(self, social_set_id: int) -> dict:
        return self._request("GET", f"/social-sets/{social_set_id}") or {}

    # --- Drafts ---

    def create_draft(self, social_set_id: int, payload: dict) -> dict:
        return self._request("POST", f"/social-sets/{social_set_id}/drafts", json=payload) or {}

    def get_draft(
        self, social_set_id: int, draft_id: str, *, exclude_comment_markers: bool = False
    ) -> dict:
        params = {"exclude_comment_markers": "true"} if exclude_comment_markers else None
        return (
            self._request(
                "GET", f"/social-sets/{social_set_id}/drafts/{draft_id}", params=params
            )
            or {}
        )

    def update_draft(
        self,
        social_set_id: int,
        draft_id: str,
        payload: dict,
        *,
        exclude_comment_markers: bool = False,
    ) -> dict:
        return (
            self._request(
                "PATCH",
                f"/social-sets/{social_set_id}/drafts/{draft_id}",
                json=payload,
                params={"exclude_comment_markers": "true"}
                if exclude_comment_markers
                else None,
            )
            or {}
        )

    def delete_draft(self, social_set_id: int, draft_id: str) -> None:
        self._request("DELETE", f"/social-sets/{social_set_id}/drafts/{draft_id}")

    def list_drafts(self, social_set_id: int, **params: object) -> dict:
        return (
            self._request("GET", f"/social-sets/{social_set_id}/drafts", params=params) or {}
        )

    # --- Tags ---

    def list_tags(self, social_set_id: int, limit: int = 50, offset: int = 0) -> dict:
        return (
            self._request(
                "GET",
                f"/social-sets/{social_set_id}/tags",
                params={"limit": limit, "offset": offset},
            )
            or {}
        )

    def create_tag(self, social_set_id: int, name: str) -> dict:
        validate_length(name, 1, 32, "Tag name")
        return (
            self._request("POST", f"/social-sets/{social_set_id}/tags", json={"name": name}) or {}
        )

    def ensure_tags(self, social_set_id: int, tag_names: list[str]) -> list[str]:
        """Create any tags that don't exist yet. Returns list of warnings."""
        if not tag_names:
            return []
        for name in tag_names:
            validate_length(name, 1, 32, "Tag name")
        warnings: list[str] = []
        existing_names: set[str] = set()
        offset = 0
        while True:
            page = self.list_tags(social_set_id, limit=50, offset=offset)
            results = page.get("results", [])
            existing_names.update(t.get("name", "").lower() for t in results)
            if len(results) < 50:
                break
            offset += 50
        for name in tag_names:
            if name.lower() not in existing_names:
                try:
                    self.create_tag(social_set_id, name)
                except APIError:
                    warnings.append(f"Could not create tag '{name}'")
        return warnings

    def resolve_tag_slugs(
        self, social_set_id: int, values: list[str], *, for_draft: bool = False,
    ) -> dict[str, str]:
        groups = {0: values} if for_draft else None
        resolved, oversized = self._resolve_tag_slugs(social_set_id, values, groups)
        if oversized:
            raise TypefullyError(DRAFT_TAG_COUNT_ERROR, code="invalid_input")
        return resolved

    def resolve_batch_tag_slugs(
        self, social_set_id: int, groups: dict[int, list[str]],
    ) -> tuple[dict[str, str], set[int]]:
        values = sorted({tag for group in groups.values() for tag in group})
        return self._resolve_tag_slugs(social_set_id, values, groups)

    def _resolve_tag_slugs(
        self, social_set_id: int, values: list[str], groups: dict[int, list[str]] | None,
    ) -> tuple[dict[str, str], set[int]]:
        """Map each input name/exact slug to its authoritative slug before draft writes.

        Unlike ensure_tags (which retains its warning-list contract), resolution
        failures are fatal. Never guess slugs from display names.
        """
        if not values:
            return {}, set()
        tags = []
        offset = 0
        while True:
            page = self.list_tags(social_set_id, limit=50, offset=offset)
            items = page.get("results", [])
            tags.extend(items)
            if not items:
                if page.get("next"):
                    raise TypefullyError("Tag pagination returned an empty page", code="tag_resolution_failed")
                break
            offset += len(items)
            if not page.get("next") and len(items) < 50:
                break

        aliases = {}

        def find(value):
            exact = [tag for tag in tags if tag.get("slug") == value]
            if exact:
                return exact[0]["slug"]
            matches = [tag for tag in tags if tag.get("name", "").casefold() == value.casefold()]
            exact_names = [tag for tag in matches if tag.get("name") == value]
            matches = exact_names or matches
            if len(matches) > 1:
                raise TypefullyError(
                    f"Ambiguous tag name '{value}'; pass its exact slug",
                    code="tag_resolution_failed",
                )
            if matches:
                slug = matches[0].get("slug")
                if not isinstance(slug, str) or not slug:
                    raise TypefullyError("Tag response is missing its slug", code="tag_resolution_failed")
                return slug
            return aliases.get(value.casefold())

        oversized = set()
        if groups is not None:
            def identity(value):
                slug = find(value)
                return ("slug", slug) if slug is not None else ("new", value.casefold())

            oversized = {
                index for index, group in groups.items()
                if len(group) > DRAFT_TAG_LIMIT
                and len({identity(value) for value in group}) > DRAFT_TAG_LIMIT
            }
            if oversized:
                valid_tags = {
                    value for index, group in groups.items() if index not in oversized
                    for value in group
                }
                values = [value for value in values if value in valid_tags]

        # Validate all new names before creating any tags.
        for value in values:
            if find(value) is None:
                validate_length(value, 1, 32, "Tag name")
        resolved = {}
        for value in values:
            slug = find(value)
            if slug is None:
                created = self.create_tag(social_set_id, value)
                slug = created.get("slug")
                if not isinstance(slug, str) or not slug:
                    raise TypefullyError("Created tag response is missing its slug", code="tag_resolution_failed")
                tags.append({"name": value, **created})
                aliases[value.casefold()] = slug
            resolved[value] = slug
        return resolved, oversized

    # --- Media ---

    def request_upload(self, social_set_id: int, file_name: str, alt_text: str | None = None) -> dict:
        payload = {"file_name": file_name}
        if alt_text is not None:
            payload["alt_text"] = alt_text
        return (
            self._request(
                "POST",
                f"/social-sets/{social_set_id}/media/upload",
                json=payload,
            )
            or {}
        )

    def upload_to_s3(self, upload_url: str, file_path: str) -> None:
        """Upload file to S3 presigned URL. No Content-Type header (breaks signature)."""
        with open(file_path, "rb") as f:
            resp = httpx.put(upload_url, content=f.read(), timeout=120.0)
        if not resp.is_success:
            raise APIError(resp.status_code, "S3 upload failed")

    def get_media(self, social_set_id: int, media_id: str) -> dict:
        """Get current media status."""
        return self._request("GET", f"/social-sets/{social_set_id}/media/{media_id}") or {}

    def update_media(self, social_set_id: int, media_id: str, alt_text: str | None) -> dict:
        """Update alt text; None explicitly clears the stored value."""
        return self._request(
            "PATCH", f"/social-sets/{social_set_id}/media/{media_id}",
            json={"alt_text": alt_text},
        ) or {}

    # --- Recent (with pagination) ---

    def list_recent(
        self,
        social_set_id: int,
        limit: int = 3,
        since: str = "",
        until: str = "",
    ) -> list[dict]:
        """List recently published posts. Paginates if date range given."""
        if not since and not until:
            data = self.list_drafts(
                social_set_id,
                status="published",
                order_by="-published_at",
                limit=limit,
            )
            return data.get("results", [])

        # Paginate through date range
        results: list[dict] = []
        offset = 0
        page_size = 50
        while True:
            data = self.list_drafts(
                social_set_id,
                status="published",
                order_by="-published_at",
                limit=page_size,
                offset=offset,
            )
            page = data.get("results", [])
            if not page:
                break
            for d in page:
                raw_pub = d.get("published_at")
                if not raw_pub:
                    continue
                pub = raw_pub[:10]
                if until and pub > until:
                    continue
                if since and pub < since:
                    return results
                results.append(d)
            if len(page) < page_size:
                break
            offset += page_size
        return results

    # --- Analytics ---

    def list_analytics(
        self,
        social_set_id: int,
        platform: str = "x",
        start_date: str = "",
        end_date: str = "",
        include_replies: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        """List post analytics for a platform."""
        params: dict = {"limit": limit, "offset": offset}
        if start_date:
            params["start_date"] = start_date
        if end_date:
            params["end_date"] = end_date
        if include_replies:
            params["include_replies"] = "true"
        return (
            self._request(
                "GET",
                f"/social-sets/{social_set_id}/analytics/{platform}/posts",
                params=params,
            )
            or {}
        )

    def get_follower_analytics(
        self,
        social_set_id: int,
        platform: str = "x",
        start_date: str = "",
        end_date: str = "",
    ) -> dict:
        params: dict = {}
        if start_date:
            params["start_date"] = start_date
        if end_date:
            params["end_date"] = end_date
        return (
            self._request(
                "GET",
                f"/social-sets/{social_set_id}/analytics/{platform}/followers",
                params=params,
            )
            or {}
        )

    # --- Queue ---

    def get_queue(
        self,
        social_set_id: int,
        start_date: str = "",
        end_date: str = "",
    ) -> dict:
        """Get queue timeline with scheduled drafts."""
        params: dict = {}
        if start_date:
            params["start_date"] = start_date
        if end_date:
            params["end_date"] = end_date
        return (
            self._request("GET", f"/social-sets/{social_set_id}/queue", params=params)
            or {}
        )

    def get_queue_schedule(self, social_set_id: int) -> dict:
        """Get queue schedule rules (posting times/days)."""
        return (
            self._request("GET", f"/social-sets/{social_set_id}/queue/schedule")
            or {}
        )

    def set_queue_schedule(self, social_set_id: int, rules: list) -> dict:
        """Set queue schedule rules."""
        return (
            self._request(
                "PUT",
                f"/social-sets/{social_set_id}/queue/schedule",
                json={"rules": rules},
            )
            or {}
        )

    # --- LinkedIn ---

    def resolve_linkedin_org(
        self,
        social_set_id: int,
        organization_url: str,
    ) -> dict:
        """Resolve a LinkedIn company URL to mention syntax."""
        return (
            self._request(
                "GET",
                f"/social-sets/{social_set_id}/linkedin/organizations/resolve",
                params={"organization_url": organization_url},
            )
            or {}
        )

    # --- Draft comments ---

    def list_engagements(self, social_set_id: int, draft_id: int) -> dict:
        path = f"/social-sets/{social_set_id}/drafts/{draft_id}/engagements"
        return self._request("GET", path) or {}

    def get_engagement_parent(self, social_set_id: int, draft_id: int) -> dict:
        path = f"/social-sets/{social_set_id}/drafts/{draft_id}/parent"
        return self._request("GET", path) or {}

    def create_engagement(
        self, social_set_id: int, draft_id: int, engagement_id: int, offset_seconds: int
    ) -> dict:
        path = f"/social-sets/{social_set_id}/drafts/{draft_id}/engagements"
        payload = {"draft_id": engagement_id, "offset_seconds": offset_seconds,
                   "engagement_kind": "quote"}
        return self._request("POST", path, json=payload) or {}

    def update_engagement(
        self, social_set_id: int, draft_id: int, engagement_id: int, offset_seconds: int
    ) -> dict:
        path = f"/social-sets/{social_set_id}/drafts/{draft_id}/engagements/{engagement_id}"
        return self._request("PATCH", path, json={"offset_seconds": offset_seconds}) or {}

    def detach_engagement(self, social_set_id: int, draft_id: int, engagement_id: int) -> None:
        path = f"/social-sets/{social_set_id}/drafts/{draft_id}/engagements/{engagement_id}"
        self._request("DELETE", path)

    def list_comment_threads(self, social_set_id: int, draft_id: str, **params: object) -> dict:
        return (
            self._request(
                "GET", f"/social-sets/{social_set_id}/drafts/{draft_id}/comment-threads", params=params
            )
            or {}
        )

    def create_comment_thread(self, social_set_id: int, draft_id: str, payload: dict) -> dict:
        return (
            self._request(
                "POST", f"/social-sets/{social_set_id}/drafts/{draft_id}/comment-threads", json=payload
            )
            or {}
        )

    def reply_to_comment_thread(
        self, social_set_id: int, draft_id: str, thread_id: str, text: str
    ) -> dict:
        return (
            self._request(
                "POST",
                f"/social-sets/{social_set_id}/drafts/{draft_id}/comment-threads/{thread_id}/comments",
                json={"text": text},
            )
            or {}
        )

    def resolve_comment_thread(self, social_set_id: int, draft_id: str, thread_id: str) -> dict:
        return (
            self._request(
                "POST",
                f"/social-sets/{social_set_id}/drafts/{draft_id}/comment-threads/{thread_id}/resolve",
            )
            or {}
        )

    def update_comment(
        self, social_set_id: int, draft_id: str, thread_id: str, comment_id: str, text: str
    ) -> dict:
        return (
            self._request(
                "PATCH",
                f"/social-sets/{social_set_id}/drafts/{draft_id}/comment-threads/{thread_id}/comments/{comment_id}",
                json={"text": text},
            )
            or {}
        )

    def delete_comment_thread(self, social_set_id: int, draft_id: str, thread_id: str) -> None:
        self._request(
            "DELETE", f"/social-sets/{social_set_id}/drafts/{draft_id}/comment-threads/{thread_id}"
        )

    def delete_comment(
        self, social_set_id: int, draft_id: str, thread_id: str, comment_id: str
    ) -> None:
        self._request(
            "DELETE",
            f"/social-sets/{social_set_id}/drafts/{draft_id}/comment-threads/{thread_id}/comments/{comment_id}",
        )

    # --- Rate-limited batch operations ---

    def rate_delay(self) -> None:
        time.sleep(self.RATE_LIMIT_DELAY)
