import asyncio
import time
import unittest
from decimal import Decimal
from typing import Awaitable
from unittest.mock import AsyncMock, MagicMock

from hummingbot.connector.derivative.decibel_perpetual import decibel_perpetual_constants as CONSTANTS
from hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_api_order_book_data_source import (
    DecibelPerpetualAPIOrderBookDataSource,
)
from hummingbot.core.data_type.common import TradeType
from hummingbot.core.data_type.funding_info import FundingInfo, FundingInfoUpdate
from hummingbot.core.data_type.order_book_message import OrderBookMessage, OrderBookMessageType


class TestDecibelPerpetualAPIOrderBookDataSource(unittest.TestCase):
    def setUp(self):
        self.trading_pairs = ["BTC-USD", "ETH-USD"]

        # Mock connector
        self.connector = MagicMock()
        self.connector.api_key = "test_api_key"
        self.connector.exchange_symbol_associated_to_pair = AsyncMock(side_effect=self._exchange_symbol_mock)
        self.connector.trading_pair_associated_to_exchange_symbol = AsyncMock(side_effect=self._trading_pair_mock)
        self.connector.get_last_traded_prices = AsyncMock(return_value={"BTC-USD": 50000.0, "ETH-USD": 3000.0})

        # Mock API factory
        self.api_factory = MagicMock()

        # Create data source
        self.data_source = DecibelPerpetualAPIOrderBookDataSource(
            trading_pairs=self.trading_pairs,
            connector=self.connector,
            api_factory=self.api_factory,
            domain=CONSTANTS.DEFAULT_DOMAIN,
        )

    def async_run_with_timeout(self, coroutine: Awaitable, timeout: float = 1):
        ret = asyncio.get_event_loop().run_until_complete(asyncio.wait_for(coroutine, timeout))
        return ret

    async def _exchange_symbol_mock(self, trading_pair: str):
        """Convert BTC-USD to BTC/USD"""
        return trading_pair.replace("-", "/")

    async def _trading_pair_mock(self, exchange_symbol: str):
        """Convert BTC/USD to BTC-USD"""
        return exchange_symbol.replace("/", "-")

    def test_initialization(self):
        """Test that data source initializes correctly"""
        self.assertEqual(self.data_source._trading_pairs, self.trading_pairs)
        self.assertEqual(self.data_source._connector, self.connector)
        self.assertEqual(self.data_source._api_factory, self.api_factory)
        self.assertEqual(self.data_source._domain, CONSTANTS.DEFAULT_DOMAIN)
        self.assertIsNone(self.data_source._ping_task)

    def test_get_headers_with_api_key(self):
        """Test headers include API key when available"""
        headers = self.data_source._get_headers()
        self.assertIn("Authorization", headers)
        self.assertEqual(headers["Authorization"], "Bearer test_api_key")

    def test_get_headers_without_api_key(self):
        """Test headers without API key"""
        self.connector.api_key = None
        headers = self.data_source._get_headers()
        self.assertNotIn("Authorization", headers)

    def test_get_last_traded_prices(self):
        """Test getting last traded prices"""
        prices = self.async_run_with_timeout(
            self.data_source.get_last_traded_prices(self.trading_pairs)
        )

        self.assertEqual(prices["BTC-USD"], 50000.0)
        self.assertEqual(prices["ETH-USD"], 3000.0)
        self.connector.get_last_traded_prices.assert_called_once_with(trading_pairs=self.trading_pairs)

    def test_request_order_book_snapshot(self):
        """Test requesting order book snapshot"""
        # Mock REST assistant
        mock_rest_assistant = AsyncMock()
        self.api_factory.get_rest_assistant = AsyncMock(return_value=mock_rest_assistant)

        mock_response = {
            "bids": [[50000.0, 1.5], [49999.0, 2.0]],
            "asks": [[50001.0, 1.0], [50002.0, 1.5]],
            "timestamp": 1234567890000
        }
        mock_rest_assistant.execute_request = AsyncMock(return_value=mock_response)

        # Execute
        response = self.async_run_with_timeout(
            self.data_source._request_order_book_snapshot("BTC-USD")
        )

        # Verify
        self.assertEqual(response, mock_response)
        mock_rest_assistant.execute_request.assert_called_once()
        call_kwargs = mock_rest_assistant.execute_request.call_args.kwargs
        self.assertIn("BTC/USD", str(call_kwargs["params"]["market"]))

    def test_order_book_snapshot(self):
        """Test creating OrderBookMessage from snapshot"""
        # Mock REST assistant
        mock_rest_assistant = AsyncMock()
        self.api_factory.get_rest_assistant = AsyncMock(return_value=mock_rest_assistant)

        mock_response = {
            "bids": [[50000.0, 1.5], [49999.0, 2.0]],
            "asks": [[50001.0, 1.0], [50002.0, 1.5]],
            "timestamp": 1234567890000
        }
        mock_rest_assistant.execute_request = AsyncMock(return_value=mock_response)

        # Execute
        message = self.async_run_with_timeout(
            self.data_source._order_book_snapshot("BTC-USD")
        )

        # Verify
        self.assertIsInstance(message, OrderBookMessage)
        self.assertEqual(message.type, OrderBookMessageType.SNAPSHOT)
        self.assertEqual(message.content["trading_pair"], "BTC-USD")
        self.assertEqual(len(message.content["bids"]), 2)
        self.assertEqual(len(message.content["asks"]), 2)
        self.assertEqual(message.content["bids"][0], ("50000.0", "1.5"))

    def test_get_funding_info(self):
        """Test getting funding info"""
        # Mock REST assistant
        mock_rest_assistant = AsyncMock()
        self.api_factory.get_rest_assistant = AsyncMock(return_value=mock_rest_assistant)

        mock_response = {
            "market": "BTC/USD",
            "mark_px": 50000.0,
            "oracle_px": 50001.0,
            "funding_rate_bps": 5,  # 0.05%
            "open_interest": 1000000.0
        }
        mock_rest_assistant.execute_request = AsyncMock(return_value=mock_response)

        # Execute
        funding_info = self.async_run_with_timeout(
            self.data_source.get_funding_info("BTC-USD")
        )

        # Verify
        self.assertIsInstance(funding_info, FundingInfo)
        self.assertEqual(funding_info.trading_pair, "BTC-USD")
        self.assertEqual(funding_info.mark_price, Decimal("50000.0"))
        self.assertEqual(funding_info.index_price, Decimal("50001.0"))
        self.assertEqual(funding_info.rate, Decimal("0.0005"))  # 5 bps = 0.0005
        self.assertGreater(funding_info.next_funding_utc_timestamp, time.time())

    def test_connected_websocket_assistant(self):
        """Test WebSocket connection"""
        # Mock WS assistant
        mock_ws_assistant = AsyncMock()
        self.api_factory.get_ws_assistant = AsyncMock(return_value=mock_ws_assistant)
        mock_ws_assistant.connect = AsyncMock()

        # Execute
        ws_assistant = self.async_run_with_timeout(
            self.data_source._connected_websocket_assistant()
        )

        # Verify
        self.assertEqual(ws_assistant, mock_ws_assistant)
        mock_ws_assistant.connect.assert_called_once()
        call_kwargs = mock_ws_assistant.connect.call_args.kwargs
        self.assertIn("wss://", call_kwargs["ws_url"])
        self.assertEqual(call_kwargs["ping_timeout"], CONSTANTS.WS_PING_INTERVAL)

    def test_subscribe_channels(self):
        """Test subscribing to WebSocket channels"""
        # Mock WS assistant
        mock_ws_assistant = AsyncMock()
        mock_ws_assistant.send = AsyncMock()

        # Execute
        self.async_run_with_timeout(
            self.data_source._subscribe_channels(mock_ws_assistant)
        )

        # Verify - should send 3 subscriptions per trading pair (orderbook, trades, prices)
        self.assertEqual(mock_ws_assistant.send.call_count, 6)  # 2 pairs * 3 channels

        # Check that subscriptions were sent
        calls = mock_ws_assistant.send.call_args_list
        topics = [call.args[0].payload["params"]["topic"] for call in calls]

        self.assertIn("market_depth:BTC/USD", topics)
        self.assertIn("market_trades:BTC/USD", topics)
        self.assertIn("market_price:BTC/USD", topics)

    def test_process_order_book_message(self):
        """Test processing order book update message"""
        # Setup message queue
        self.data_source._message_queue = {
            self.data_source._diff_messages_queue_key: asyncio.Queue()
        }

        message = {
            "topic": "market_depth:BTC/USD",
            "data": {
                "bids": [[50000.0, 1.5]],
                "asks": [[50001.0, 1.0]],
                "timestamp": 1234567890000
            }
        }

        # Execute
        self.async_run_with_timeout(
            self.data_source._process_order_book_message(message)
        )

        # Verify message was queued
        queue = self.data_source._message_queue[self.data_source._diff_messages_queue_key]
        self.assertEqual(queue.qsize(), 1)

        order_book_msg = queue.get_nowait()
        self.assertEqual(order_book_msg.type, OrderBookMessageType.DIFF)
        self.assertEqual(order_book_msg.content["trading_pair"], "BTC-USD")

    def test_process_trade_message(self):
        """Test processing trade message"""
        # Setup message queue
        self.data_source._message_queue = {
            self.data_source._trade_messages_queue_key: asyncio.Queue()
        }

        message = {
            "topic": "market_trades:BTC/USD",
            "data": {
                "trades": [
                    {
                        "trade_id": "trade_123",
                        "price": 50000.0,
                        "size": 1.5,
                        "is_buy": True,
                        "timestamp": 1234567890000
                    },
                    {
                        "trade_id": "trade_124",
                        "price": 50001.0,
                        "size": 2.0,
                        "is_buy": False,
                        "timestamp": 1234567891000
                    }
                ]
            }
        }

        # Execute
        self.async_run_with_timeout(
            self.data_source._process_trade_message(message)
        )

        # Verify messages were queued
        queue = self.data_source._message_queue[self.data_source._trade_messages_queue_key]
        self.assertEqual(queue.qsize(), 2)

        # Check first trade
        trade_msg = queue.get_nowait()
        self.assertEqual(trade_msg.type, OrderBookMessageType.TRADE)
        self.assertEqual(trade_msg.content["trading_pair"], "BTC-USD")
        self.assertEqual(trade_msg.content["trade_type"], TradeType.BUY.value)
        self.assertEqual(trade_msg.content["price"], "50000.0")

    def test_process_funding_info_message(self):
        """Test processing funding info message"""
        # Setup message queue
        self.data_source._message_queue = {
            self.data_source._funding_info_messages_queue_key: asyncio.Queue()
        }

        message = {
            "topic": "market_price:BTC/USD",
            "data": {
                "funding_rate_bps": 10,  # 0.1%
                "mark_px": 50000.0
            }
        }

        # Execute
        self.async_run_with_timeout(
            self.data_source._process_funding_info_message(message)
        )

        # Verify message was queued
        queue = self.data_source._message_queue[self.data_source._funding_info_messages_queue_key]
        self.assertEqual(queue.qsize(), 1)

        funding_update = queue.get_nowait()
        self.assertIsInstance(funding_update, FundingInfoUpdate)
        self.assertEqual(funding_update.trading_pair, "BTC-USD")
        self.assertEqual(funding_update.rate, Decimal("0.001"))  # 10 bps = 0.001
