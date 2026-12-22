"""Archive listing and download helpers for liveatc.net.

The /archive.php page has two <select> elements:
  1. facility — human-readable names (e.g. "KJFK Gnd/Twr"), value is a
     facility key (e.g. "KJFK-GndTwr") — NOT the Icecast mount_id.
  2. time — "HHMM-HHMMZ" slot options for the current UTC date.

Submitting the form returns short-lived signed URLs for:
  - MP3: https://archive.liveatc.net/{key}/{filename}.mp3?md5=...&expires=...
  - M4A: https://www.liveatc.net/archive-cache/{filename}.m4a?md5=...&expires=...

Direct CDN URLs (without md5/expires params) return "Link Required" — signed
URLs from the form submission are required. The form is also guarded by
Cloudflare Turnstile, requiring a real non-headless browser session.

For bulk downloading, use examples/archive_scraper.py which runs inside the
FlareSolverr Docker container (non-headless Chrome + Xvfb bypasses Turnstile).
The build_archive_url() helper constructs the static URL pattern for reference
but these URLs will be rejected by the server without signing.
"""
import re
import time
from pathlib import Path
from typing import List, Optional

import requests
from bs4 import BeautifulSoup

from .models import ArchiveFile
from .transport import (ARCHIVE_BASE, Transport, UnexpectedPageError, default_transport,
                        network, require_liveatc_page)

_ARCHIVE_FILE_RE = re.compile(
    r"([a-zA-Z0-9_]+)-(\d{8})-(\d{4}Z)\.mp3", re.IGNORECASE
)

# Time slots available on the archive page (48 per day)
ARCHIVE_TIME_SLOTS = [
    f"{h:02d}{m:02d}Z"
    for h in range(24)
    for m in (0, 30)
]


def parse_archive_html(html: str, mount_id: str) -> List[ArchiveFile]:
    """Parse /archive.php?m={mount_id} → list of ArchiveFile.

    Constructs CDN URLs directly from the time-slot select options,
    since the form itself requires POST + redirect to resolve the file.
    """
    soup = BeautifulSoup(html, "lxml")
    results = []

    # Try direct MP3 option values first (older page format)
    for option in soup.find_all("option"):
        value = option.get("value", "")
        m = _ARCHIVE_FILE_RE.search(value)
        if m:
            mid, date, time_ = m.group(1), m.group(2), m.group(3)
            filename = f"{mid}-{date}-{time_}.mp3"
            url = f"{ARCHIVE_BASE}/{mid}/{filename}"
            results.append(ArchiveFile(
                mount_id=mid,
                filename=filename,
                date=date,
                time=time_,
                url=url,
            ))

    # Also check direct links
    for a in soup.find_all("a", href=True):
        href = a["href"]
        m = _ARCHIVE_FILE_RE.search(href)
        if m and "archive.liveatc.net" in href:
            mid, date, time_ = m.group(1), m.group(2), m.group(3)
            filename = f"{mid}-{date}-{time_}.mp3"
            results.append(ArchiveFile(
                mount_id=mid,
                filename=filename,
                date=date,
                time=time_,
                url=href,
            ))

    # Deduplicate by filename
    seen = set()
    deduped = []
    for af in results:
        if af.filename not in seen:
            seen.add(af.filename)
            deduped.append(af)

    return deduped


def fetch_archive_listing(mount_id: str,
                          transport: Optional[Transport] = None) -> List[ArchiveFile]:
    """Return the archive files that the page of a mount point lists.

    A page that lists none raises :class:`UnexpectedPageError`: the current
    site offers only a form there, so an empty list would say nothing about
    what the archive holds.
    """
    t = transport or default_transport()
    html = t.get_text("/archive.php", params={"m": mount_id})
    files = parse_archive_html(require_liveatc_page(html), mount_id)
    if not files:
        raise UnexpectedPageError(f"/archive.php lists no file for {mount_id!r}")
    return files


def list_archive_facilities(transport: Optional[Transport] = None) -> List[dict]:
    """Return all feeds that have archive files available.

    Parses the facility <select> on /archive.php, which lists every feed
    that has audio in the archive (3,400+ entries).

    Returns list of dicts with keys: display_name, facility_key
    """
    t = transport or default_transport()
    html = require_liveatc_page(t.get_text("/archive.php"))
    soup = BeautifulSoup(html, "lxml")
    selects = soup.find_all("select")
    if not selects:
        raise UnexpectedPageError("no facility list on /archive.php")
    fac_sel = selects[0]
    return [
        {"display_name": o.get_text(strip=True), "facility_key": o.get("value", "")}
        for o in fac_sel.find_all("option")
    ]


def build_archive_url(mount_id: str, date: str, time_z: str) -> str:
    """Construct an archive MP3 URL directly.

    Args:
        mount_id: e.g. "kjfk_app"
        date: "YYYYMMDD"
        time_z: "HHMM" or "HHMMZ" — Z appended if missing
    """
    if not time_z.endswith("Z"):
        time_z = time_z + "Z"
    filename = f"{mount_id}-{date}-{time_z}.mp3"
    return f"{ARCHIVE_BASE}/{mount_id}/{filename}"


#: An ID3 tag or the header of an MPEG layer III frame.
_MP3_START = re.compile(rb"ID3|\xff[\xe2\xe3\xf2\xf3\xfa\xfb]")


def _is_audio(data: bytes, content_type: str) -> bool:
    """MP3 at the first byte is audio, whatever its label. Else it must not be
    text, and needs an MP4 header or an MPEG frame near the start: a cut of a
    stream can start inside a frame."""
    if _MP3_START.match(data):
        return True
    if content_type.lower().startswith(("text/", "application/json")) \
            or data.lstrip().startswith((b"<", b"{", b"Link Required")):
        return False
    return data[4:8] == b"ftyp" or bool(re.search(rb"\xff[\xe0-\xff]", data[:4096]))


def download_archive_file(archive_file: ArchiveFile,
                          dest_dir: str,
                          transport: Optional[Transport] = None) -> Path:
    """Download a single archive MP3. Returns the local path. An answer that is
    not audio raises :class:`UnexpectedPageError` and leaves no file."""
    t = transport or default_transport()
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    out_path = dest / archive_file.filename
    resp = t.get(archive_file.url)
    resp.raise_for_status()
    data, content_type = resp.content, resp.headers.get("Content-Type", "")
    if not _is_audio(data, content_type):
        raise UnexpectedPageError(f"no audio at {archive_file.url} ({content_type}): {data[:60]!r}")
    out_path.write_bytes(data)
    return out_path


def _record(session, url: str, dest: Path, seconds: int) -> int:
    """Write the stream at *url* to *dest* for *seconds*; returns the bytes written.

    A failed recording leaves *dest* as it was.
    """
    with network(url):
        resp = session.get(url, stream=True)
        resp.raise_for_status()
        content_type = resp.headers.get("Content-Type", "")
        chunks = (c for c in resp.iter_content(chunk_size=4096) if c)
        first = b""
        for chunk in chunks:
            first += chunk
            if len(first) >= 4096:
                break
    if not _is_audio(first, content_type):
        resp.close()
        raise UnexpectedPageError(f"no audio stream ({content_type}): {first[:60]!r}")
    deadline = time.monotonic() + seconds
    part = dest.with_name(dest.name + ".part")
    try:
        with open(part, "wb") as fh, network(url):
            total = fh.write(first)
            for chunk in chunks:
                total += fh.write(chunk)
                if time.monotonic() >= deadline:
                    break
        part.replace(dest)
    finally:
        part.unlink(missing_ok=True)
        resp.close()
    return total


def stream_live(mount_id: str, dest_path: str, seconds: int = 30,
                transport: Optional[Transport] = None) -> int:
    """Record ``seconds`` of live audio from a mount point to an MP3 file.

    Uses curl_cffi (Chrome impersonation) for the actual stream connection —
    d.liveatc.net is Cloudflare-protected but curl_cffi bypasses it natively
    without needing a FlareSolverr session.  Falls back to the provided
    transport session if curl_cffi is unavailable.

    Returns number of bytes written.
    """
    url = f"https://d.liveatc.net/{mount_id}"
    dest = Path(dest_path)
    dest.parent.mkdir(parents=True, exist_ok=True)

    try:
        from curl_cffi.requests import Session as CurlSession
    except ImportError:
        session = (transport or default_transport()).session
    else:
        session = CurlSession(impersonate="chrome")
    return _record(session, url, dest, seconds)


def download_range(mount_id: str,
                   date: str,
                   hours: List[int],
                   dest_dir: str,
                   transport: Optional[Transport] = None) -> List[Path]:
    """Download specific hours (UTC) of archive audio for a mount point.

    Args:
        mount_id: e.g. "kjfk_app"
        date: "YYYYMMDD"
        hours: list of UTC hours, e.g. [12, 13, 14]
        dest_dir: local directory to save MP3 files

    Each hour produces two 30-minute files (HH00Z and HH30Z).
    Returns the downloaded paths. A half hour that the server does not have
    (HTTP 404) is skipped; any other failure raises.
    """
    t = transport or default_transport()
    paths = []
    for hour in hours:
        for minute in (0, 30):
            time_z = f"{hour:02d}{minute:02d}Z"
            url = build_archive_url(mount_id, date, time_z)
            filename = f"{mount_id}-{date}-{time_z}.mp3"
            af = ArchiveFile(mount_id=mount_id, filename=filename,
                             date=date, time=time_z, url=url)
            try:
                path = download_archive_file(af, dest_dir, transport=t)
                paths.append(path)
            except requests.HTTPError as exc:
                if exc.response is None or exc.response.status_code != 404:
                    raise
    return paths
