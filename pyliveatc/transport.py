"""HTTP transport for pyliveatc.

LiveATC.net is Cloudflare-protected. Use FlareSolverr for full access:

  PYLIVEATC_MODE=flaresolverr PYLIVEATC_FLARESOLVERR=http://host:8191 python ...

Environment variables (prefix PYLIVEATC_):
  PYLIVEATC_MODE        : "flaresolverr" (recommended) | "curl_cffi" | "requests" | "wayback"
  PYLIVEATC_FLARESOLVERR: FlareSolverr base URL, e.g. http://192.168.1.116:8191
                          (do NOT include /v1 — appended automatically by unblock_requests)
  PYLIVEATC_ANON        : "1" sends each request through a proxy (extra ``anon``,
                          modes "curl_cffi" and "requests" only)
  PYLIVEATC_DELAY       : float seconds between requests (default 1.5)

Access notes:
  - Scraping (search, feedindex, topfeeds): works via flaresolverr or wayback.
  - Live streams (d.liveatc.net): require a valid cf_clearance cookie from
    www.liveatc.net — FlareSolverr solves this; use get_stream_url() then
    stream_bytes() with the returned session/cookies.
  - Archive downloads: LiveATC now issues short-lived signed URLs via a
    Turnstile-protected form (archive-response.php). Direct CDN links are
    rejected with "Link Required". Automation requires a full browser session
    that can solve the Turnstile widget and submit the archive form.
"""
import functools
import inspect
import logging
import os
import re
import time
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Optional
from urllib.parse import urlsplit

import requests

BASE_URL = "https://www.liveatc.net"
ARCHIVE_BASE = "https://archive.liveatc.net"
STREAM_BASE = "https://d.liveatc.net"

_ENV = "PYLIVEATC_"
_DEFAULT_DELAY = float(os.environ.get(f"{_ENV}DELAY", "1.5"))
#: Seconds to connect, and seconds of silence; not a limit on a whole stream.
DEFAULT_TIMEOUT = (10.0, 60.0)

_last_request: float = 0.0
_min_delay: float = _DEFAULT_DELAY
_default_transport: Optional["Transport"] = None


class UnexpectedPageError(RuntimeError):
    """The server answered, but not with what was asked for: a bot challenge, a
    "Link Required" page, or a page with new markup."""


class NoFeedsFound(UnexpectedPageError):
    """A search read no feed, from a page that is not a station without feeds.
    The page does not show which cause applies."""


class TransportError(RuntimeError):
    """No answer arrived: a refused connection, a time out, a cut download or a
    bot challenge. An HTTP error status raises :class:`requests.HTTPError`."""


# The query of an audio file is its signature ("?md5=...&expires=..."), also inside another address.
_SIGNATURE = re.compile(r"(\.(?:mp3|m4a)(?:\?|%3F))[^\s'\"<>]+", re.IGNORECASE)
#: The address that :func:`network` asks for, for the log lines of the request.
_asked: ContextVar[Optional[str]] = ContextVar("pyliveatc_asked", default=None)


def hide_signature(text: str, url: str = "") -> str:
    """*text* without the query of *url* and of each audio file."""
    query = urlsplit(url).query
    if query:
        text = text.replace("?" + query, "?***")
    return _SIGNATURE.sub(r"\1***", text)


def _hide_in_error(exc: BaseException, url: str) -> None:
    """Mask the texts of *exc* and of the errors that it holds: a traceback prints
    them all. ``exc.request`` and ``exc.response`` keep the real address."""
    todo, seen = [exc], set()
    while todo:
        error = todo.pop()
        if id(error) in seen:
            continue
        seen.add(id(error))
        error.args = tuple(hide_signature(a, url) if isinstance(a, str) else a for a in error.args)
        todo += [e for e in (*error.args, error.__cause__, error.__context__) if isinstance(e, BaseException)]


class _HideSignature(logging.Filter):
    """Masks the log lines of a request inside :func:`network`, and no other."""

    def filter(self, record):
        url = _asked.get()
        if url is not None:
            record.msg, record.args = hide_signature(record.getMessage(), url), None
        return True


for _name in ("urllib3.connectionpool", "urllib3.util.retry", "unblock_requests"):
    logging.getLogger(_name).addFilter(_HideSignature())


@contextmanager
def network(url: str):
    """Raise :class:`TransportError` for a failure of the request inside.

    No error text and no log line shows the signature of a download address.
    """
    token = _asked.set(url)
    try:
        yield
    except (requests.HTTPError, UnexpectedPageError) as exc:
        _hide_in_error(exc, url)
        raise
    except Exception as exc:  # requests and curl_cffi share no base class
        _hide_in_error(exc, url)
        raise TransportError(f"{hide_signature(url, url)}: {exc}") from exc
    finally:
        _asked.reset(token)


def require_liveatc_page(html: str) -> str:
    """*html*, if its title names LiveATC, as each page of the site does."""
    title = re.search(r"<title[^<>]*>([^<]*)", html, re.IGNORECASE)
    if not title or "liveatc" not in title.group(1).lower():
        raise UnexpectedPageError(f"not a LiveATC page, title: {title.group(1).strip() if title else None!r}")
    return html


def _strip_v1(url: str) -> str:
    """Normalise FlareSolverr URL — strip trailing /v1 if present.

    unblock_requests appends /v1 itself; passing it twice causes 404.
    """
    return url.rstrip("/").removesuffix("/v1")


def set_delay(seconds: float) -> None:
    global _min_delay
    _min_delay = max(0.0, seconds)


def _throttle() -> None:
    global _last_request
    now = time.monotonic()
    gap = now - _last_request
    if gap < _min_delay:
        time.sleep(_min_delay - gap)
    _last_request = time.monotonic()


def _takes_private(kind: type) -> bool:
    """Whether ``get(url, private=True)`` of *kind* reaches unblock_requests: a
    release before 0.4.4a1 or a subclass can lack the argument."""
    from unblock_requests import CloudflareSession

    def taken(function, *kinds):
        return any(p.name == "private" or p.kind in kinds
                   for p in inspect.signature(function).parameters.values())

    subclasses = kind.__mro__[:kind.__mro__.index(CloudflareSession)]
    return taken(CloudflareSession.request) and all(
        taken(vars(c)[name], inspect.Parameter.VAR_KEYWORD)
        for c in subclasses for name in ("get", "request") if name in vars(c))


@functools.lru_cache(maxsize=None)
def _without_archive(kind: type) -> type:
    """*kind* with the archive fallback off."""
    return type(kind.__name__, (kind,), {"_do_wayback_fallback": lambda self: False})


class Transport:
    """Requests-compatible session wrapper with CF bypass and throttling."""

    def __init__(self, mode: Optional[str] = None, anon: bool = False,
                 flaresolverr_url: Optional[str] = None,
                 timeout=DEFAULT_TIMEOUT):
        self.timeout = timeout
        self._mode = mode or os.environ.get(f"{_ENV}MODE", "curl_cffi")
        self.anon = anon or bool(os.environ.get(f"{_ENV}ANON"))
        raw_fs = flaresolverr_url or os.environ.get(f"{_ENV}FLARESOLVERR", "http://localhost:8191")
        self._flaresolverr_url = _strip_v1(raw_fs)
        self._session = None

    @property
    def session(self):
        if self._session is None:
            self._session = self._make_session()
        return self._session

    def _make_session(self):
        if self.anon:
            # a FlareSolverr browser and the wayback path connect from this address
            if self._mode in ("wayback", "flaresolverr"):
                raise ValueError(f"{_ENV}ANON does not work with mode {self._mode!r}")
            try:
                from anon_requests import ProxyType, RotatingProxySession
            except ImportError as exc:
                raise ImportError(
                    f"{_ENV}ANON needs anon_requests>=1.0.2a1: pip install 'pyliveatc[anon]'") from exc

        if self._mode == "wayback":
            from unblock_requests import CloudflareSession
            return CloudflareSession(mode="wayback")

        if self._mode == "flaresolverr":
            from unblock_requests import CloudflareSession
            return CloudflareSession(mode="flaresolverr",
                                     flaresolverr_url=self._flaresolverr_url,
                                     flaresolverr_timeout_ms=120_000)

        try:
            from unblock_requests import CloudflareSession
            inner = CloudflareSession(mode=self._mode)
        except Exception:
            import requests
            inner = requests.Session()

        if self.anon:
            return RotatingProxySession(proxy_type=ProxyType.SOCKS5, session_factory=lambda: inner)

        return inner

    def _for(self, url: str, params=None):
        """The session for *url* and its extra arguments. A signed address opens a
        file for each person who has it, so it never goes to the web archive."""
        session = self.session
        if not _SIGNATURE.search(url + ("?params" if params else "")):
            return session, {}
        try:
            from unblock_requests import CloudflareSession
        except ImportError:
            return session, {}
        inner = session.session if self.anon else session
        if not isinstance(inner, CloudflareSession):
            return session, {}
        archive_only = inner._resolved_mode() == "wayback"
        if not archive_only and not inner._do_wayback_fallback():
            return session, {}
        if self.anon or archive_only:
            # anon_requests binds its proxy check to this object: no other can stand in
            if _takes_private(type(inner)):
                return session, {"private": True}
            raise RuntimeError("the address is signed, so it is not sent to the Wayback Machine. "
                               "With anon, 'unblock_requests>=0.4.6a1' can download it")
        # ``private`` would also switch PROXY_ON_429 off. The view has the attributes
        # of the session itself: one curl session, the same cookies and headers.
        view = object.__new__(_without_archive(type(inner)))
        view.__dict__ = inner.__dict__
        return view, {}

    def timeout_for(self, session):
        """The timeout set on *session*, else that of the transport."""
        return getattr(session, "timeout", None) or self.timeout

    def get(self, path: str, params=None, base: str = BASE_URL, **kwargs):
        _throttle()
        url = base + path if path.startswith("/") else path
        kwargs.setdefault("timeout", self.timeout_for(self.session))
        with network(url):
            session, private = self._for(url, params)
            return session.get(url, params=params, **{**kwargs, **private})

    def post(self, path: str, data: dict, **kwargs):
        _throttle()
        url = BASE_URL + path
        kwargs.setdefault("timeout", self.timeout_for(self.session))
        with network(url):
            return self.session.post(url, data=data, **kwargs)

    def get_text(self, path: str, params=None, base: str = BASE_URL, **kwargs) -> str:
        r = self.get(path, params=params, base=base, **kwargs)
        r.raise_for_status()
        return r.text

    def get_bytes(self, url: str, **kwargs) -> bytes:
        _throttle()
        kwargs.setdefault("timeout", self.timeout_for(self.session))
        with network(url):
            session, private = self._for(url, kwargs.get("params"))
            r = session.get(url, **{**kwargs, **private})
            r.raise_for_status()
            return r.content

    def get_cf_cookies(self) -> dict:
        """Return Cloudflare clearance cookies from the current session.

        With FlareSolverr mode the session already holds cf_clearance after
        the first request.  In other modes this returns an empty dict.
        """
        try:
            jar = self.session.cookies
            return {c.name: c.value for c in jar} if hasattr(jar, "__iter__") else {}
        except Exception:
            return {}

    def stream_bytes(self, url: str, nbytes: int = 65536, **kwargs) -> bytes:
        """Read ``nbytes`` from a streaming URL (e.g. a live Icecast stream).

        Uses curl_cffi (Chrome impersonation) which bypasses Cloudflare natively
        on d.liveatc.net.  Falls back to the configured session if curl_cffi is
        unavailable or ``anon`` is set.
        """
        def read(session=None) -> bytes:
            _throttle()
            options = dict(kwargs)
            options.setdefault("timeout", self.timeout_for(self.session))
            with network(url):
                private = {}
                if session is None:
                    session, private = self._for(url, kwargs.get("params"))
                r = session.get(url, stream=True, **{**options, **private})
                r.raise_for_status()
                chunks = []
                got = 0
                for chunk in r.iter_content(chunk_size=min(nbytes, 8192)):
                    chunks.append(chunk)
                    got += len(chunk)
                    if got >= nbytes:
                        break
                r.close()
            return b"".join(chunks)[:nbytes]

        if self.anon:
            return read()
        try:
            from curl_cffi.requests import Session as CurlSession
        except ImportError:
            return read()
        with CurlSession(impersonate="chrome") as cs:
            return read(cs)

    def close(self) -> None:
        if self._session is not None:
            try:
                self._session.close()
            except Exception:
                pass
            self._session = None


def default_transport() -> Transport:
    global _default_transport
    if _default_transport is None:
        _default_transport = Transport()
    return _default_transport


def reset_default_transport() -> None:
    global _default_transport
    if _default_transport is not None:
        _default_transport.close()
        _default_transport = None
