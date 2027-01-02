"""The CLI's one HTTP call site, routed through citadel.net.open_url.

Every URL the CLI reaches is operator configuration (a base URL from the environment plus a
fixed path); routing through ``open_url`` enforces the http(s)-only scheme guard and ensures
any ``HTTPError`` response stream is closed before propagating.
"""

from __future__ import annotations

import urllib.error
import urllib.request

from citadel.net import open_url


def reachable(url: str, timeout: float = 5.0) -> int:
    """The status code, or an exception if nothing answered. The body is not read.

    A health endpoint's answer is the status, not the payload: parsing whatever comes back
    turns "mlflow is up and says OK" into a JSON error.
    """
    request = urllib.request.Request(url, method="GET")
    try:
        with open_url(request, timeout=timeout) as response:
            return int(response.status)
    except urllib.error.HTTPError as exc:
        try:
            exc.close()
        except OSError:
            pass
        raise
