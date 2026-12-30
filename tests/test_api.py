"""Tests for UHomeApi — transport layer + endpoints."""

import asyncio
from unittest.mock import patch

import aiohttp
import pytest
from aioresponses import aioresponses
from yarl import URL

from utec_client.api import UHomeApi
from utec_client.auth import AbstractAuth
from utec_client.const import API_BASE_URL
from utec_client.exceptions import ApiError


class _FakeAuth(AbstractAuth):
    def __init__(self, session):
        super().__init__(session)

    async def async_get_access_token(self):
        return "tok"


@pytest.mark.asyncio
async def test_discover_devices_200_returns_json():
    async with aiohttp.ClientSession() as session:
        api = UHomeApi(_FakeAuth(session))
        with aioresponses() as mock:
            mock.post(API_BASE_URL, payload={"payload": {"devices": []}})
            result = await api.discover_devices()
            assert result == {"payload": {"devices": []}}


@pytest.mark.asyncio
async def test_discover_devices_201_returns_json():
    async with aiohttp.ClientSession() as session:
        api = UHomeApi(_FakeAuth(session))
        with aioresponses() as mock:
            mock.post(API_BASE_URL, status=201, payload={"ok": 1})
            result = await api.discover_devices()
            assert result == {"ok": 1}


@pytest.mark.asyncio
async def test_discover_devices_204_returns_empty_dict():
    async with aiohttp.ClientSession() as session:
        api = UHomeApi(_FakeAuth(session))
        with aioresponses() as mock:
            mock.post(API_BASE_URL, status=204)
            result = await api.discover_devices()
            assert result == {}


@pytest.mark.asyncio
async def test_discover_devices_400_raises_api_error():
    async with aiohttp.ClientSession() as session:
        api = UHomeApi(_FakeAuth(session))
        with aioresponses() as mock:
            mock.post(API_BASE_URL, status=400, body="Bad Request")
            with pytest.raises(ApiError) as exc:
                await api.discover_devices()
            assert "400" in str(exc.value)


@pytest.mark.asyncio
async def test_500_retries_once_after_30_seconds_and_returns_result():
    async with aiohttp.ClientSession() as session:
        api = UHomeApi(_FakeAuth(session))
        with aioresponses() as mock, patch("asyncio.sleep") as sleep:
            mock.post(API_BASE_URL, status=500, body="Server Error")
            mock.post(API_BASE_URL, payload={"ok": 1})
            assert await api.discover_devices() == {"ok": 1}
            sleep.assert_awaited_once_with(30)


@pytest.mark.asyncio
async def test_second_500_raises_api_error_without_third_attempt():
    async with aiohttp.ClientSession() as session:
        api = UHomeApi(_FakeAuth(session))
        with aioresponses() as mock, patch("asyncio.sleep") as sleep:
            mock.post(API_BASE_URL, status=500, body="Server Error", repeat=True)
            with pytest.raises(ApiError) as exc:
                await api.discover_devices()
            assert exc.value.status_code == 500
            assert len(mock.requests[("POST", URL(API_BASE_URL))]) == 2
            sleep.assert_awaited_once_with(30)


# --- Endpoint payload shapes (reads) ---


def _last_request_body(mock, url=API_BASE_URL):
    key = ("POST", __import__("yarl").URL(url))
    call = mock.requests[key][-1]
    return call.kwargs.get("json")


@pytest.mark.asyncio
async def test_discover_devices_payload_has_discovery_header():
    async with aiohttp.ClientSession() as session:
        api = UHomeApi(_FakeAuth(session))
        with aioresponses() as mock:
            mock.post(API_BASE_URL, payload={})
            await api.discover_devices()
            body = _last_request_body(mock)
            assert body["header"]["namespace"] == "Uhome.Device"
            assert body["header"]["name"] == "Discovery"
            assert body["header"]["payloadVersion"] == "1"
            assert "messageId" in body["header"]


@pytest.mark.asyncio
async def test_query_device_sends_single_device_id():
    async with aiohttp.ClientSession() as session:
        api = UHomeApi(_FakeAuth(session))
        with aioresponses() as mock:
            mock.post(API_BASE_URL, payload={})
            await api.query_device("abc")
            body = _last_request_body(mock)
            assert body["header"]["name"] == "Query"
            assert body["payload"]["devices"] == [{"id": "abc"}]


@pytest.mark.asyncio
async def test_get_device_state_multi_with_custom_data():
    async with aiohttp.ClientSession() as session:
        api = UHomeApi(_FakeAuth(session))
        with aioresponses() as mock:
            mock.post(API_BASE_URL, payload={})
            await api.get_device_state(["a", "b"], {"k": 1})
            body = _last_request_body(mock)
            devices = body["payload"]["devices"]
            assert devices == [
                {"id": "a", "custom_data": {"k": 1}},
                {"id": "b", "custom_data": {"k": 1}},
            ]


@pytest.mark.asyncio
async def test_get_device_state_multi_without_custom_data():
    async with aiohttp.ClientSession() as session:
        api = UHomeApi(_FakeAuth(session))
        with aioresponses() as mock:
            mock.post(API_BASE_URL, payload={})
            await api.get_device_state(["a"], None)
            body = _last_request_body(mock)
            assert body["payload"]["devices"] == [{"id": "a"}]


# --- Endpoint payload shapes (writes) ---


@pytest.mark.asyncio
async def test_send_command_includes_arguments_when_provided():
    async with aiohttp.ClientSession() as session:
        api = UHomeApi(_FakeAuth(session))
        with aioresponses() as mock:
            mock.post(API_BASE_URL, payload={})
            await api.send_command("dev-1", "st.switchLevel", "setLevel", {"level": 50})
            body = _last_request_body(mock)
            cmd = body["payload"]["devices"][0]["command"]
            assert cmd["capability"] == "st.switchLevel"
            assert cmd["name"] == "setLevel"
            assert cmd["arguments"] == {"level": 50}


@pytest.mark.asyncio
async def test_send_command_omits_arguments_when_none():
    async with aiohttp.ClientSession() as session:
        api = UHomeApi(_FakeAuth(session))
        with aioresponses() as mock:
            mock.post(API_BASE_URL, payload={})
            await api.send_command("dev-1", "st.switch", "on", None)
            body = _last_request_body(mock)
            cmd = body["payload"]["devices"][0]["command"]
            assert "arguments" not in cmd


@pytest.mark.asyncio
async def test_set_push_status_payload_shape():
    async with aiohttp.ClientSession() as session:
        api = UHomeApi(_FakeAuth(session))
        with aioresponses() as mock:
            mock.post(API_BASE_URL, payload={})
            await api.set_push_status("https://hook.test", "tok-abc")
            body = _last_request_body(mock)
            assert body["header"]["namespace"] == "Uhome.Configure"
            assert body["header"]["name"] == "Set"
            assert body["payload"] == {
                "configure": {
                    "notification": {
                        "access_token": "tok-abc",
                        "url": "https://hook.test",
                    }
                }
            }


# --- Helper methods ---


@pytest.mark.asyncio
async def test_validate_auth_true_on_success():
    async with aiohttp.ClientSession() as session:
        api = UHomeApi(_FakeAuth(session))
        with aioresponses() as mock:
            mock.post(API_BASE_URL, payload={})
            assert await api.validate_auth() is True


@pytest.mark.asyncio
async def test_validate_auth_false_on_api_error():
    async with aiohttp.ClientSession() as session:
        api = UHomeApi(_FakeAuth(session))
        with aioresponses() as mock:
            mock.post(API_BASE_URL, status=401, body="no")
            assert await api.validate_auth() is False


@pytest.mark.asyncio
async def test_async_create_request_generates_unique_message_ids():
    async with aiohttp.ClientSession() as session:
        api = UHomeApi(_FakeAuth(session))
        from utec_client.api import ApiNamespace, ApiOperation

        req1 = await api.async_create_request(ApiNamespace.DEVICE, ApiOperation.QUERY, {})
        req2 = await api.async_create_request(ApiNamespace.DEVICE, ApiOperation.QUERY, {})
        assert req1["header"]["messageId"] != req2["header"]["messageId"]


@pytest.mark.asyncio
async def test_async_create_request_accepts_none_parameters():
    async with aiohttp.ClientSession() as session:
        api = UHomeApi(_FakeAuth(session))
        from utec_client.api import ApiNamespace, ApiOperation

        req = await api.async_create_request(
            ApiNamespace.DEVICE,
            ApiOperation.DISCOVERY,
            None,
        )
        assert req["payload"] is None


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [200, 201, 202, 204, 400])
async def test_response_release_preserves_outcome(status):
    """Release must not mask a result or HTTP error.

    What aiohttp's ``release()`` actually returns and does is pinned by the
    real-response tests in test_response_release.py; this keeps a cheap
    unit-level outcome check.
    """
    from unittest.mock import AsyncMock, MagicMock

    auth = MagicMock()
    response = MagicMock()
    response.status = status
    response.json = AsyncMock(return_value={"ok": True})
    response.text = AsyncMock(return_value="bad request")
    auth.async_make_auth_request = AsyncMock(return_value=response)
    api = UHomeApi(auth)
    if status == 400:
        with pytest.raises(ApiError) as exc:
            await api._async_make_request()
        assert exc.value.status_code == 400
    else:
        assert await api._async_make_request() == ({} if status == 204 else {"ok": True})
    response.release.assert_called_once_with()


# --- Transport error surface ---


@pytest.mark.asyncio
async def test_network_timeout_bubbles_up():
    async with aiohttp.ClientSession() as session:
        api = UHomeApi(_FakeAuth(session))
        with aioresponses() as mock:
            mock.post(API_BASE_URL, exception=TimeoutError())
            with pytest.raises(asyncio.TimeoutError):
                await api.discover_devices()


@pytest.mark.asyncio
async def test_client_connection_error_bubbles_up():
    async with aiohttp.ClientSession() as session:
        api = UHomeApi(_FakeAuth(session))
        with aioresponses() as mock:
            mock.post(API_BASE_URL, exception=aiohttp.ClientConnectionError("boom"))
            with pytest.raises(aiohttp.ClientConnectionError):
                await api.discover_devices()


@pytest.mark.asyncio
async def test_429_rate_limit_raises_api_error():
    async with aiohttp.ClientSession() as session:
        api = UHomeApi(_FakeAuth(session))
        with aioresponses() as mock:
            mock.post(API_BASE_URL, status=429, body="rate limit")
            with pytest.raises(ApiError) as exc:
                await api.discover_devices()
            assert "429" in str(exc.value)


@pytest.mark.asyncio
async def test_401_unauthorized_raises_api_error():
    async with aiohttp.ClientSession() as session:
        api = UHomeApi(_FakeAuth(session))
        with aioresponses() as mock:
            mock.post(API_BASE_URL, status=401, body="unauthorized")
            with pytest.raises(ApiError) as exc:
                await api.discover_devices()
            assert "401" in str(exc.value)
