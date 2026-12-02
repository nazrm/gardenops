"""HTTP access for fixed public providers without cross-origin redirects."""

from __future__ import annotations

import urllib.request


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        return None


def open_fixed_provider(request: urllib.request.Request, *, timeout: float):
    """Open a request whose URL is constructed from a trusted provider origin."""
    return urllib.request.build_opener(_NoRedirectHandler()).open(request, timeout=timeout)
