"""The one URL normalisation used for every comparison WSP makes.

Result dedup, diversity scoring, research fusion and the v3 observation
``url.canonical`` value all compare URLs. Before 5.0 each had its own rules
(scheme, ``www.``, trailing slash, tracking parameters, ports were handled
differently in six places). They now share these functions:

- ``canonical_url`` - a normalised URL with scheme, for display and the v3
  ``canonical`` value;
- ``url_key`` - the same without scheme, the identity used for dedup and
  fusion (``http`` and ``https`` copies of a page are one page);
- ``strip_tracking_params`` - remove tracking parameters but keep the URL as
  the user should see and open it;
- ``host_and_path`` - for path-prefix rules such as ``github.com/org``;
- ``domain_filters`` - the ``include_domains`` / ``exclude_domains`` of a
  search as bare hostnames that are safe to put after ``site:``.

No network access: redirects and content-level canonical links are out of
scope.
"""

from __future__ import annotations

import ipaddress
import re
from typing import Any, Iterable, List, Optional, Tuple
from urllib.parse import SplitResult, parse_qsl, unquote, urlencode, urlsplit, urlunsplit


_BAD_URL_CHARACTERS = re.compile(r"[\x00-\x1f\x7f-\x9f\ufffd]")
# UTF-8 bytes decoded as Latin-1, or a dangling encoding marker after a
# digit-bearing ASCII token (the observed Querit `1712aznkjÂ` shape). Do not
# reject accents generally: Zürich, São_Paulo and Ãngela are valid IRIs.
_URL_MOJIBAKE = re.compile(
    r"[ÂÃ][\x80-\xbf]|(?<![A-Za-z0-9])(?=[A-Za-z0-9]*[0-9])[A-Za-z0-9]+[ÂÃ](?=$|[/?&#=])"
)


def sane_result_url(url: object) -> bool:
    """Conservatively reject corrupt URLs, including percent-encoded damage.

    This is a text sanity check, not a language, reachability or SSRF check.
    Decode once so valid UTF-8 escapes survive and provider query re-encoding
    cannot hide control characters or the recorded mojibake shape.
    """
    if not isinstance(url, str) or not url:
        return False
    if _BAD_URL_CHARACTERS.search(url):
        return False
    decoded = unquote(url)
    if _BAD_URL_CHARACTERS.search(decoded):
        return False
    try:
        parts = urlsplit(decoded)
    except ValueError:
        return False
    return not _URL_MOJIBAKE.search(parts.path + "?" + parts.query)


def clean_result_urls(payload: dict) -> None:
    """Filter every provider's search results before ranking and caching."""
    results = payload.get("results") or []
    kept = [item for item in results if sane_result_url(item.get("url"))]
    dropped = len(results) - len(kept)
    if dropped:
        payload["results"] = kept
        metadata = payload.setdefault("metadata", {})
        metadata["invalid_urls_dropped"] = metadata.get("invalid_urls_dropped", 0) + dropped


TRACKING_PARAMETER_NAMES = frozenset(
    {
        "dclid",
        "fbclid",
        "gclid",
        "igshid",
        "mc_cid",
        "mc_eid",
        "mkt_tok",
        "msclkid",
        "oly_anon_id",
        "oly_enc_id",
        "ref",
        "srsltid",
        "vero_id",
        "yclid",
        "_ga",
    }
)

# Host prefixes that serve the same page as the bare host. Only stripped when
# at least two labels remain, so "m.com" stays "m.com".
_ALIAS_HOST_PREFIXES = ("www.", "m.", "amp.")
# AMP renderings of a page: a trailing "/amp" path segment, a leading "/amp/"
# segment, or an amp query marker.
_AMP_PATH_SUFFIX = re.compile(r"/amp/?$", re.IGNORECASE)
_AMP_PATH_PREFIX = re.compile(r"^/amp(?=/)", re.IGNORECASE)


def url_parts(value: object) -> Optional[SplitResult]:
    """Parse a URL or host-like value without letting parser errors escape."""
    if not isinstance(value, str) or not value.strip():
        return None
    candidate = value.strip()
    if any(character.isspace() for character in candidate):
        return None
    try:
        parsed = urlsplit(candidate)
    except (TypeError, ValueError):
        return None
    if not parsed.netloc and not parsed.scheme:
        try:
            parsed = urlsplit("//" + candidate)
        except (TypeError, ValueError):
            return None
    return parsed


def normalized_host(parsed: Any) -> str:
    """Lower-cased, IDNA-encoded host (IP addresses unchanged)."""
    try:
        host = parsed.hostname or ""
    except ValueError:
        return ""
    host = host.rstrip(".").casefold()
    if not host:
        return ""
    try:
        ipaddress.ip_address(host)
        return host
    except ValueError:
        pass
    try:
        return host.encode("idna").decode("ascii").lower()
    except UnicodeError:
        return host


def is_tracking_parameter(name: str) -> bool:
    normalized = name.casefold()
    return normalized.startswith("utm_") or normalized in TRACKING_PARAMETER_NAMES


def _is_amp_marker(name: str, value: str) -> bool:
    lowered = name.casefold()
    return lowered == "amp" or (lowered == "outputtype" and value.casefold() == "amp")


def _identity_host(host: str) -> str:
    try:
        ipaddress.ip_address(host)
        return host
    except ValueError:
        pass
    stripped = True
    while stripped:  # "www.m.example.com" -> "example.com"
        stripped = False
        for prefix in _ALIAS_HOST_PREFIXES:
            if host.startswith(prefix) and host.count(".") >= 2:
                host, stripped = host[len(prefix):], True
    return host


def canonical_url(url: object) -> str:
    """Normalised URL for comparison: one spelling per page, scheme kept.

    Lower-cases scheme and host, IDNA-encodes the host, drops ``www.``, ``m.``
    and ``amp.`` host aliases, default ports, the fragment, a trailing slash,
    AMP path segments and query markers, and tracking parameters (``utm_*``,
    ``gclid``, ``srsltid``, ...). Remaining query pairs, which often identify
    the page (``watch?v=``), are kept and sorted. Returns "" for invalid input.
    """
    parsed = url_parts(url)
    if parsed is None:
        return ""
    host = normalized_host(parsed)
    if not host:
        return ""
    host = _identity_host(host)
    try:
        port = parsed.port
    except ValueError:
        return ""
    scheme = parsed.scheme.casefold()
    display = f"[{host}]" if ":" in host else host
    if port is not None and not ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
        netloc = f"{display}:{port}"
    else:
        netloc = display
    path = _AMP_PATH_PREFIX.sub("", _AMP_PATH_SUFFIX.sub("", parsed.path)).rstrip("/")
    try:
        pairs = parse_qsl(parsed.query, keep_blank_values=True)
    except ValueError:
        return ""
    kept = sorted(
        (name, value) for name, value in pairs
        if not is_tracking_parameter(name) and not _is_amp_marker(name, value)
    )
    return urlunsplit((scheme, netloc, path, urlencode(kept, doseq=True), ""))


def url_key(url: object) -> str:
    """Identity of a page across scheme and presentation variants ("" if invalid)."""
    canonical = canonical_url(url)
    return canonical.split("://", 1)[1] if "://" in canonical else canonical.lstrip("/")


def strip_tracking_params(url: str) -> str:
    """Remove tracking parameters only; the URL otherwise stays as given."""
    if not url:
        return ""
    # Preserve the original damage for the shared result filter and its count;
    # urlsplit would silently discard newlines and tabs here.
    if not sane_result_url(url):
        return url
    try:
        parsed = urlsplit(url)
        pairs = parse_qsl(parsed.query, keep_blank_values=True)
    except ValueError:
        return url
    kept = [(name, value) for name, value in pairs if not is_tracking_parameter(name)]
    return urlunsplit(parsed._replace(query=urlencode(kept, doseq=True)))


def host_and_path(url: str) -> str:
    """Identity host plus path without trailing slash, for path-prefix rules."""
    parsed = url_parts(url)
    if parsed is None:
        return ""
    host = normalized_host(parsed)
    if not host:
        return ""
    return f"{_identity_host(host)}{parsed.path.rstrip('/')}"


# Domain filters. Brave, Serper, SerpBase, You.com and Firecrawl take them as
# ``site:`` / ``-site:`` operators inside the query text, so an entry must be a
# bare hostname and nothing else: anything that could carry a second operator
# ("site:evil.com", "--help") is rejected here, not escaped later.
SITE_OPERATOR_LIMIT = 10  # operators per list
_FILTER_HOST = re.compile(
    r"(?=.{1,253}\Z)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+(?:[a-z]{2,63}|xn--[a-z0-9-]{1,59})"
)
# A suffix filter such as ``.gov`` or ``*.ac.uk``: the labels after the dot.
_FILTER_SUFFIX = re.compile(
    r"(?=.{1,253}\Z)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)*(?:[a-z]{2,63}|xn--[a-z0-9-]{1,59})"
)
_FILTER_SEPARATORS = re.compile(r"[\s,]+")


def domain_filter_tokens(value: Any) -> List[str]:
    """The entries of a domain filter: a string or a list, split on commas and spaces.

    An LLM passes ``"docs.rs"``, ``"docs.rs, tokio.rs"`` or ``["docs.rs"]`` for
    the same thing. Blank entries are dropped; nothing else is judged here.
    """
    if value is None:
        return []
    items = value if isinstance(value, (list, tuple)) else [value]
    tokens: List[str] = []
    for item in items:
        if item is not None:
            tokens.extend(token for token in _FILTER_SEPARATORS.split(str(item)) if token)
    return tokens


def domain_filter_host(entry: str) -> Optional[str]:
    """One domain-filter entry as a bare ASCII hostname, or None if it is not a domain.

    A URL is reduced to its host (scheme, userinfo, port and path dropped),
    ``www.`` and a trailing dot are removed and an internationalised name is
    converted to punycode. Only ``label.label.tld`` made of ``[a-z0-9-]`` is
    accepted, so the result is always safe to put after ``site:``. An entry
    written as a suffix (``.gov``, ``*.ac.uk``) stays a suffix: ``gov``,
    ``ac.uk``, which ``site:`` also takes.
    """
    candidate = entry.strip()
    if candidate.startswith((".", "*.")):
        return _filter_suffix(candidate.removeprefix("*").removeprefix("."))
    try:
        host = urlsplit(candidate if "://" in candidate else "//" + candidate).hostname
    except ValueError:
        return None
    if not host:
        return None
    host = host.removesuffix(".")
    if host.startswith("www.") and host.count(".") >= 2:
        host = host[4:]
    try:
        host = host.encode("idna").decode("ascii")
    except UnicodeError:
        return None
    return host if _FILTER_HOST.fullmatch(host) else None


def _filter_suffix(suffix: str) -> Optional[str]:
    try:
        suffix = suffix.lower().encode("idna").decode("ascii")
    except UnicodeError:
        return None
    return suffix if _FILTER_SUFFIX.fullmatch(suffix) else None


def wildcard_domain_entries(value: Any) -> List[str]:
    """Domain-filter entries for an API field that takes ``*.example.com`` (Tavily).

    Hosts come out as from :func:`domain_filter_host`; a wildcard entry
    (``.example.com``, ``*.example.com``) becomes ``*.example.com``, the form such
    a field documents. Whether the field takes a bare public suffix such as
    ``*.gov`` is the caller's concern. Unusable entries are skipped.
    """
    entries: List[str] = []
    for token in domain_filter_tokens(value):
        host = domain_filter_host(token)
        if host is None:
            continue
        entry = f"*.{host}" if token.strip().startswith((".", "*.")) else host
        if entry not in entries:
            entries.append(entry)
    return entries


def _hosts(tokens: List[str]) -> List[str]:
    hosts: List[str] = []
    for token in tokens:
        host = domain_filter_host(token)
        if host is not None and host not in hosts:
            hosts.append(host)
    return hosts


def domain_filters(include: Any, exclude: Any) -> Tuple[List[str], List[str]]:
    """Validated ``(include, exclude)`` hostnames for one search.

    Each argument may be a string (comma or space separated) or a list. An
    unusable exclude entry is skipped. A host named in both lists is excluded.
    Raises ``ValueError`` (the message is meant for the caller) when include
    entries were given but none is left: searching unrestricted would answer a
    different question than the one asked.
    """
    include_tokens = domain_filter_tokens(include)
    include_hosts = _hosts(include_tokens)
    exclude_hosts = _hosts(domain_filter_tokens(exclude))
    if include_tokens and not include_hosts:
        shown = ", ".join(repr(token[:60]) for token in include_tokens[:3])
        raise ValueError(
            "Invalid include_domains value: {}{}. Entries must be hostnames such as docs.rs "
            "(a list, or one string separated by commas or spaces).".format(
                shown, ", ..." if len(include_tokens) > 3 else ""
            )
        )
    allowed = [host for host in include_hosts if host not in exclude_hosts]
    if include_hosts and not allowed:
        raise ValueError(
            "Invalid include_domains value: every domain is also in exclude_domains, "
            "which takes precedence, so no domain is left to search."
        )
    return allowed, exclude_hosts

# Strict families take precedence over the generic sk-/fc- path-slug exception.
_SECRET_PREFIX = re.compile(
    r"(?<![A-Za-z0-9])(?:"
    r"(?:sk-ant-|gh[pousr]_|github_pat_|xox[baprs]-|BSA|tvly-|pplx-|gsk_|hf_|sk_live_|rk_live_)[A-Za-z0-9_-]{10,}"
    r"|(?:AKIA|ASIA)[A-Z0-9]{16}|AIza[A-Za-z0-9_-]{30,}"
    r"|eyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"
    r")"
)
_GENERIC_SK = re.compile(r"(?<![A-Za-z0-9])(?:sk|fc)-[A-Za-z0-9_-](?:\.?[A-Za-z0-9_-]){9,}")
_URL_HEAD = re.compile(r"[A-Za-z][A-Za-z0-9+.\-]*://([^/?#]*)[^?#]*")


def _word_slug(token: str, after: str) -> bool:
    base, dot, ext = token.rpartition(".")
    if dot:
        if "." in base or after not in ("", "/", "?", "#") or not re.fullmatch(r"[a-z0-9]{1,5}", ext):
            return False
        token = base
    chunks = [c for c in re.split(r"[-_.]", token[3:]) if c]
    return (len(chunks) >= 2 and any(len(c) >= 3 and c.isalpha() for c in chunks)
            and all(re.fullmatch(r"[a-z]{2,20}|[0-9]{2,4}", c) for c in chunks))


def url_carries_secret(url: str, held_secrets: Iterable[str] = ()) -> bool:
    """Detect credentials in a URL, including twice percent-decoded forms."""
    secrets = tuple(s for s in held_secrets if isinstance(s, str) and len(s) >= 8)
    form = url
    for _ in range(3):
        if any(s in form or unquote(s) in form for s in secrets):
            return True
        head = _URL_HEAD.match(form)
        if head and "@" in head.group(1):
            return True
        if _SECRET_PREFIX.search(form):
            return True
        for match in _GENERIC_SK.finditer(form):
            if not (head and head.end(1) <= match.start() and match.end() <= head.end()
                    and _word_slug(match.group(), form[match.end():match.end() + 1])):
                return True
        form = unquote(form)
    return False
