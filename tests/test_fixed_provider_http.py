"""Fixed upstream providers must not redirect or return unbounded bodies."""

from io import BytesIO
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError
from urllib.request import Request

import pytest
from fastapi import HTTPException

from gardenops.routers.gardens import _geocode_query
from gardenops.services.fixed_provider_http import (
    _NoRedirectHandler,
    open_fixed_provider,
)


def test_fixed_provider_opener_disables_redirects() -> None:
    opener = MagicMock()
    request = Request("https://api.met.no/weatherapi/locationforecast/2.0/compact")
    with patch(
        "gardenops.services.fixed_provider_http.urllib.request.build_opener",
        return_value=opener,
    ) as build:
        open_fixed_provider(request, timeout=5)
    handler = build.call_args.args[0]
    assert isinstance(handler, _NoRedirectHandler)
    assert handler.redirect_request(request, None, 302, "Found", {}, "http://127.0.0.1/") is None
    opener.open.assert_called_once_with(request, timeout=5)


def test_nominatim_redirect_is_rejected() -> None:
    redirect = HTTPError(
        "https://nominatim.openstreetmap.org/search",
        302,
        "Found",
        {"Location": "http://127.0.0.1/"},
        BytesIO(),
    )
    with patch("gardenops.routers.gardens.open_fixed_provider", side_effect=redirect):
        with pytest.raises(HTTPException) as denied:
            _geocode_query("Oslo")
    assert denied.value.status_code == 502


def test_nominatim_oversized_response_is_rejected() -> None:
    response = MagicMock()
    response.read.return_value = b"x" * 200_001
    with patch("gardenops.routers.gardens.open_fixed_provider") as open_provider:
        open_provider.return_value.__enter__.return_value = response
        with pytest.raises(HTTPException) as denied:
            _geocode_query("Oslo")
    assert denied.value.status_code == 502
    response.read.assert_called_once_with(200_001)
