# Web Search Plus for Hermes 6.0.0

Use the new links view when selecting sources to read.

```python
web_search_plus(query="Python asyncio TaskGroup official documentation", count=3, detail="links")
```

This returns titles, URLs, available dates and the search header. Omit `detail` or set it to `"standard"` to include snippets. Both views can reuse a cached result. Research still performs its usual work even when page excerpts are hidden.

## Search behavior

- When several callers submit the same normal search in one process, they can share one cache fill. Each caller gets its own execution ID. A failed, empty or slow search can still lead to another request. Explicit cache bypass and research calls stay independent.
- Documentation searches can move the named project's reference pages ahead of blogs, including when a provider is pinned. Ranking uses domain and path signals. Check the source before relying on its contents.
- With a short wall-clock budget, automatic search can start a second provider earlier. This can incur another charge. Explicit hedge delays and request limits still apply.
- Search result processing and cache hits use less local CPU time in our offline benchmarks. Network and provider latency still account for most of a typical live search.

## Upgrading from 5.2.0

Existing provider keys and settings can stay in place. The v3 contract and SQLite schema are unchanged. Cache identity now includes more provider, locale and filtering settings. Expect a cold first request after upgrading. No manual cache deletion is needed.

The plugin declares the same tools, hooks and environment requirements. Once your installation channel provides 6.0.0, update and verify the active profile.

```bash
hermes plugins update web-search-plus
hermes web-search-plus status
hermes web-search-plus doctor --json
```

The catalog can still point to an earlier revision until its pin is updated. Check the installed plugin version before using `detail`.
