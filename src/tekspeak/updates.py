"""Optional update check. Runs only when asked (button, or start-up check switched on). One HTTPS GET to the
public GitHub releases API; nothing about the user is sent, nothing is downloaded or installed."""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass

from .branding import APP_NAME, APP_VERSION, URL_GITHUB, URL_LATEST_API, URL_RELEASES

NEWER, LATEST, NO_RELEASES, ERROR = "newer", "latest", "no_releases", "error"


@dataclass
class UpdateResult:
    status: str
    message: str
    latest: str = ""
    url: str = URL_RELEASES


_VER = re.compile(r"^\s*v?(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:[-+._ ]*(.*))?$", re.I)


def parse_version(tag: str):
    m = _VER.match(tag or "")
    if not m:
        return None
    major, minor, patch, rest = m.groups()
    return (int(major), int(minor or 0), int(patch or 0), 0 if rest else 1)


def check_latest(current: str = APP_VERSION, api_url: str = URL_LATEST_API, timeout: float = 8.0,
                 opener=None) -> UpdateResult:
    req = urllib.request.Request(api_url, headers={"Accept": "application/vnd.github+json",
                                                  "User-Agent": f"{APP_NAME}/{current}"})
    try:
        with (opener or urllib.request.urlopen)(req, timeout=timeout) as resp:
            data = json.loads(resp.read(1_000_000).decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        exc.close()
        if exc.code == 404:
            return UpdateResult(NO_RELEASES, "You're on the latest version (no releases published yet).")
        if exc.code in (403, 429):
            return UpdateResult(ERROR, "GitHub is limiting update checks right now. Try again later.")
        return UpdateResult(ERROR, f"GitHub answered with HTTP {exc.code}.")
    except (urllib.error.URLError, OSError, TimeoutError):
        return UpdateResult(ERROR, "Couldn't reach GitHub (offline or blocked). Nothing was changed.")
    except ValueError:
        return UpdateResult(ERROR, "GitHub sent a reply this version can't read.")
    tag = str(data.get("tag_name") or "") if isinstance(data, dict) else ""
    a, b = parse_version(tag), parse_version(current)
    if not a or not b:
        return UpdateResult(ERROR, "The latest release has a tag this version can't compare.", tag)
    url = data.get("html_url")
    url = url if isinstance(url, str) and url.startswith(URL_GITHUB + "/") else URL_RELEASES
    if a > b:
        return UpdateResult(NEWER, f"Version {tag.lstrip('vV')} is available (you have {current}).", tag, url)
    return UpdateResult(LATEST, f"You're on the latest version ({current}).", tag, url)
