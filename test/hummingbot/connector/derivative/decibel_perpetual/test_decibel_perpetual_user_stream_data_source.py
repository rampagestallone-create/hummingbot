import asyncio
import unittest
from typing import Awaitable
from unittest.mock import AsyncMock, MagicMock, patch

from hummingbot.connector.derivative.decibel_perpetual import decibel_perpetual_constants as CONSTANTS
from hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_auth import DecibelPerpetualAuth
from hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_user_stream_data_source import (
    DecibelPerpetualUserStreamDataSource,
)
from hummingbot.core.web_assistant.connections.data_types import WSJSONRequest


class TestDecibelPerpetualUserStreamDataSource(unittest.TestCase):
    def setUp(self):
        self.test_private_key = "0x1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef"  # noqa: mock
        self.test_subaccount = "0xsubaccount_address_123"
        self.test_package_address = "0xpackage_address"

        # Create mock connector
        self.connector = MagicMock()
        self.connector.get_package_address = AsyncMock(return_value=self.test_package_address)

        # Create mock auth
        self.auth = MagicMock(spec=DecibelPerpetualAuth)
        self.auth.get_subaccount_address = MagicMock(return_value=self.test_subaccount)

        # Create mock API factory
        self.api_factory = MagicMock()

        # Create data source
        self.data_source = DecibelPerpetualUserStreamDataSource(
            connector=self.connector,
            api_factory=self.api_factory,
            auth=self.auth,
            domain=CONSTANTS.DEFAULT_DOMAIN,
        )

    def async_run_with_timeout(self, coroutine: Awaitable, timeout: float = 1):
        ret = asyncio.get_event_loop().run_until_complete(asyncio.wait_for(coroutine, timeout))
        return ret

    def test_initialization(self):
        """Test that data source initializes correctly"""
        self.assertEqual(self.data_source._connector, self.connector)
        self.assertEqual(self.data_source._api_factory, self.api_factory)
        self.assertEqual(self.data_source._auth, self.auth)
        self.assertEqual(self.data_source._domain, CONSTANTS.DEFAULT_DOMAIN)
        self.assertIsNone(self.data_source._ping_task)
        self.assertIsNone(self.data_source._subaccount_address)

    def test_get_subaccount_address(self):
        """Test subaccount address retrieval and caching"""
        # First call should fetch from connector and auth
        subaccount = self.async_run_with_timeout(self.data_source._get_subaccount_address())
        self.assertEqual(subaccount, self.test_subaccount)
        self.connector.get_package_address.assert_called_once()
        self.auth.get_subaccount_address.assert_called_once_with(self.test_package_address)

        # Second call should use cached value
        subaccount_2 = self.async_run_with_timeout(self.data_source._get_subaccount_address())
        self.assertEqual(subaccount_2, self.test_subaccount)
        # Should still be called only once (cached)
        self.connector.get_package_address.assert_called_once()
        self.auth.get_subaccount_address.assert_called_once()

    @patch("hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_user_stream_data_source.safe_ensure_future")
    def test_connected_websocket_assistant(self, mock_safe_ensure_future):
        """Test WebSocket connection setup"""
        mock_ws = AsyncMock()
        mock_ws.connect = AsyncMock()
        self.api_factory.get_ws_assistant = AsyncMock(return_value=mock_ws)

        ws = self.async_run_with_timeout(self.data_source._connected_websocket_assistant())

        self.assertEqual(ws, mock_ws)
        mock_ws.connect.assert_called_once()
        # Verify ping task was created
        mock_safe_ensure_future.assert_called_once()

    def test_subscribe_channels(self):
        """Test subscription to private channels"""
        mock_ws = AsyncMock()
        mock_ws.send = AsyncMock()

        self.async_run_with_timeout(self.data_source._subscribe_channels(mock_ws))

        # Should send 4 subscription requests
        self.assertEqual(mock_ws.send.call_count, 4)

        # Verify each subscription payload
        calls = mock_ws.send.call_args_list

        # Account overview
        account_overview_call = calls[0][0][0]
        self.assertIsInstance(account_overview_call, WSJSONRequest)
        self.assertEqual(account_overview_call.payload["method"], "subscribe")
        self.assertEqual(
            account_overview_call.payload["params"]["topic"],
            f"{CONSTANTS.WS_ACCOUNT_OVERVIEW_CHANNEL}:{self.test_subaccount}"
        )

        # User positions
        positions_call = calls[1][0][0]
        self.assertEqual(positions_call.payload["method"], "subscribe")
        self.assertEqual(
            positions_call.payload["params"]["topic"],
            f"{CONSTANTS.WS_USER_POSITIONS_CHANNEL}:{self.test_subaccount}"
        )

        # Open orders
        orders_call = calls[2][0][0]
        self.assertEqual(orders_call.payload["method"], "subscribe")
        self.assertEqual(
            orders_call.payload["params"]["topic"],
            f"{CONSTANTS.WS_USER_OPEN_ORDERS_CHANNEL}:{self.test_subaccount}"
        )

        # User trades
        trades_call = calls[3][0][0]
        self.assertEqual(trades_call.payload["method"], "subscribe")
        self.assertEqual(
            trades_call.payload["params"]["topic"],
            f"{CONSTANTS.WS_USER_TRADES_CHANNEL}:{self.test_subaccount}"
        )

    def test_on_user_stream_interruption(self):
        """Test handling of WebSocket interruption"""
        mock_ws = AsyncMock()
        mock_ping_task = MagicMock()
        mock_ping_task.cancel = MagicMock()
        self.data_source._ping_task = mock_ping_task

        self.async_run_with_timeout(self.data_source._on_user_stream_interruption(mock_ws))

        # Verify ping task was cancelled
        mock_ping_task.cancel.assert_called_once()
        self.assertIsNone(self.data_source._ping_task)

    def test_on_user_stream_interruption_no_ping_task(self):
        """Test interruption handling when no ping task exists"""
        mock_ws = AsyncMock()
        self.data_source._ping_task = None

        # Should not raise exception
        self.async_run_with_timeout(self.data_source._on_user_stream_interruption(mock_ws))
        self.assertIsNone(self.data_source._ping_task)

    @patch("hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_user_stream_data_source.asyncio.sleep")
    def test_ping_loop_sends_ping(self, mock_sleep):
        """Test that ping loop sends periodic pings"""
        mock_ws = AsyncMock()
        mock_ws.send = AsyncMock()

        # Make sleep raise CancelledError after first iteration
        mock_sleep.side_effect = [None, asyncio.CancelledError()]

        with self.assertRaises(asyncio.CancelledError):
            self.async_run_with_timeout(self.data_source._ping_loop(mock_ws), timeout=2)

        # Verify ping was sent
        mock_ws.send.assert_called_once()
        ping_request = mock_ws.send.call_args[0][0]
        self.assertIsInstance(ping_request, WSJSONRequest)
        self.assertEqual(ping_request.payload["method"], "ping")

    @patch("hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_user_stream_data_source.asyncio.sleep")
    def test_ping_loop_handles_disconnection(self, mock_sleep):
        """Test that ping loop exits gracefully on disconnection"""
        mock_ws = AsyncMock()
        mock_ws.send = AsyncMock(side_effect=RuntimeError("WS is not connected"))

        mock_sleep.return_value = None

        # Should exit without raising exception
        self.async_run_with_timeout(self.data_source._ping_loop(mock_ws), timeout=2)

    @patch("hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_user_stream_data_source.asyncio.sleep")
    def test_ping_loop_handles_other_exceptions(self, mock_sleep):
        """Test that ping loop handles and logs other exceptions"""
        mock_ws = AsyncMock()
        mock_ws.send = AsyncMock(side_effect=[Exception("Network error"), asyncio.CancelledError()])

        # First sleep returns normally, second raises CancelledError
        mock_sleep.side_effect = [None, None, asyncio.CancelledError()]

        with self.assertRaises(asyncio.CancelledError):
            self.async_run_with_timeout(self.data_source._ping_loop(mock_ws), timeout=2)

        # Verify it attempted to send ping and slept after error
        self.assertEqual(mock_ws.send.call_count, 1)
