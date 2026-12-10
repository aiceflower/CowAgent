import threading
from unittest.mock import patch

from channel.web.api import channels as channels_api


class _Manager:
    def __init__(self, channels=None):
        self.channels = channels or {}

    def get_channel(self, name):
        return self.channels.get(name)


class _Channel:
    channel_type = "wecom_bot"
    mode = "websocket"

    def __init__(self, connected=False, error=None):
        self._connected = connected
        self._startup_error = error
        self._startup_event = threading.Event()
        if connected or error:
            self._startup_event.set()


def _status(channel):
    manager = _Manager({"wecom_bot-test": channel})
    with patch.object(channels_api, "_live_channel_manager", return_value=manager):
        return channels_api.ChannelsHandler._get_connection_status("wecom_bot-test")


def test_connected_wecom_instance_is_reported_as_connected():
    assert _status(_Channel(connected=True)) == {"connection_status": "connected"}


def test_disconnected_wecom_instance_is_reported_as_connecting():
    assert _status(_Channel()) == {"connection_status": "connecting"}


def test_manual_check_is_reported_before_the_old_connection_stops():
    handler = channels_api.ChannelsHandler
    with handler._connection_checks_lock:
        handler._connection_checks["wecom_bot-test"] = float("inf")

    try:
        # The manager has a brief gap after removing the old instance and before
        # registering its replacement; that gap must still read as checking.
        with patch.object(channels_api, "_live_channel_manager", return_value=_Manager()):
            assert handler._get_connection_status("wecom_bot-test") == {
                "connection_status": "checking"
            }
    finally:
        with handler._connection_checks_lock:
            handler._connection_checks.pop("wecom_bot-test", None)


def test_invalid_credentials_are_reported_without_the_original_error():
    result = _status(_Channel(error="invalid bot_id or secret: private details"))

    assert result == {
        "connection_status": "failed",
        "connection_error": "invalid_credentials",
    }
    assert "private details" not in str(result)


def test_missing_live_channel_is_reported_as_not_running():
    with patch.object(channels_api, "_live_channel_manager", return_value=_Manager()):
        assert channels_api.ChannelsHandler._get_connection_status("missing") == {
            "connection_status": "failed",
            "connection_error": "not_running",
        }


def test_status_is_attached_only_to_wecom_cards():
    cards = [
        {"name": "wecom_bot", "instance_id": "wecom_bot-test"},
        {"name": "feishu", "instance_id": "feishu-test"},
    ]
    manager = _Manager({"wecom_bot-test": _Channel(connected=True)})

    with patch.object(channels_api, "_live_channel_manager", return_value=manager):
        channels_api.ChannelsHandler._attach_connection_status(cards, "instance_id")

    assert cards[0]["connection_status"] == "connected"
    assert "connection_status" not in cards[1]
