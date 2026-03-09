import asyncio
import unittest
from typing import Awaitable
from unittest.mock import AsyncMock, MagicMock, patch

from hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_auth import DecibelPerpetualAuth
from hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_transaction_builder import (
    DecibelPerpetualTransactionBuilder,
)


class TestDecibelPerpetualTransactionBuilder(unittest.TestCase):
    def setUp(self):
        self.test_private_key = "0x1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef"  # noqa: mock
        # Use valid hex address (64 hex chars)
        self.test_package_address = "0x1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef"  # noqa: mock
        self.test_fullnode_url = "https://fullnode.testnet.aptoslabs.com/v1"
        self.test_subaccount = "0xabcdef1234567890abcdef1234567890abcdef1234567890abcdef1234567890"  # noqa: mock

        # Create mock auth
        self.auth = MagicMock(spec=DecibelPerpetualAuth)
        self.auth.get_subaccount_address = MagicMock(return_value=self.test_subaccount)

        # Mock account
        mock_account = MagicMock()
        self.auth.account = mock_account

        # Create transaction builder
        self.tx_builder = DecibelPerpetualTransactionBuilder(
            auth=self.auth,
            package_address=self.test_package_address,
            fullnode_url=self.test_fullnode_url,
        )

    def async_run_with_timeout(self, coroutine: Awaitable, timeout: float = 1):
        ret = asyncio.get_event_loop().run_until_complete(asyncio.wait_for(coroutine, timeout))
        return ret

    def test_initialization(self):
        """Test that transaction builder initializes correctly"""
        self.assertEqual(self.tx_builder._auth, self.auth)
        self.assertEqual(self.tx_builder._package_address, self.test_package_address)
        self.assertEqual(self.tx_builder._fullnode_url, self.test_fullnode_url)
        self.assertIsNone(self.tx_builder._rest_client)

    @patch("hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_transaction_builder.EntryFunction")
    @patch("hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_transaction_builder.RestClient")
    def test_place_order_success(self, mock_rest_client_class, mock_entry_function):
        """Test successful order placement"""
        # Setup mocks
        mock_rest_client = AsyncMock()
        mock_rest_client_class.return_value = mock_rest_client

        # Mock EntryFunction.natural to avoid address validation
        mock_payload = MagicMock()
        mock_entry_function.natural.return_value = mock_payload

        # Mock transaction submission
        test_tx_hash = "0xtxhash123"
        mock_rest_client.submit_transaction = AsyncMock(return_value=test_tx_hash)
        mock_rest_client.wait_for_transaction = AsyncMock()

        # Mock transaction result with order ID in events
        test_order_id = "order_12345"
        mock_tx_result = {
            "success": True,
            "events": [
                {
                    "type": f"{self.test_package_address}::market::OrderPlaced",
                    "data": {
                        "order_id": test_order_id,
                        "market": "BTC/USD",
                        "price": 50000,
                    }
                }
            ]
        }
        mock_rest_client.transaction_by_hash = AsyncMock(return_value=mock_tx_result)

        # Execute
        tx_hash, order_id, timestamp = self.async_run_with_timeout(
            self.tx_builder.place_order(
                market_id="BTC/USD",
                price=500000,
                size=1000,
                is_buy=True,
                is_ioc=False,
                is_post_only=False,
            )
        )

        # Verify
        self.assertEqual(tx_hash, test_tx_hash)
        self.assertEqual(order_id, test_order_id)
        self.assertIsInstance(timestamp, float)
        self.assertGreater(timestamp, 0)

        # Verify EntryFunction.natural was called
        mock_entry_function.natural.assert_called_once()

        # Verify transaction was submitted
        mock_rest_client.submit_transaction.assert_called_once()
        mock_rest_client.wait_for_transaction.assert_called_once_with(test_tx_hash)
        mock_rest_client.transaction_by_hash.assert_called_once_with(test_tx_hash)

    @patch("hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_transaction_builder.EntryFunction")
    @patch("hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_transaction_builder.RestClient")
    def test_place_order_no_order_id_in_events(self, mock_rest_client_class, mock_entry_function):
        """Test order placement when order ID is not in events (fallback to tx hash)"""
        # Setup mocks
        mock_rest_client = AsyncMock()
        mock_rest_client_class.return_value = mock_rest_client

        # Mock EntryFunction.natural
        mock_payload = MagicMock()
        mock_entry_function.natural.return_value = mock_payload

        test_tx_hash = "0xtxhash456"
        mock_rest_client.submit_transaction = AsyncMock(return_value=test_tx_hash)
        mock_rest_client.wait_for_transaction = AsyncMock()

        # Mock transaction result WITHOUT order ID in events
        mock_tx_result = {
            "success": True,
            "events": []
        }
        mock_rest_client.transaction_by_hash = AsyncMock(return_value=mock_tx_result)

        # Execute
        tx_hash, order_id, timestamp = self.async_run_with_timeout(
            self.tx_builder.place_order(
                market_id="ETH/USD",
                price=30000,
                size=2000,
                is_buy=False,
                is_ioc=True,
                is_post_only=False,
            )
        )

        # Verify - should fallback to tx hash as order ID
        self.assertEqual(tx_hash, test_tx_hash)
        self.assertEqual(order_id, test_tx_hash)

    @patch("hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_transaction_builder.EntryFunction")
    @patch("hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_transaction_builder.RestClient")
    def test_place_order_with_flags(self, mock_rest_client_class, mock_entry_function):
        """Test order placement with IOC and POST_ONLY flags"""
        # Setup mocks
        mock_rest_client = AsyncMock()
        mock_rest_client_class.return_value = mock_rest_client

        # Mock EntryFunction.natural
        mock_payload = MagicMock()
        mock_entry_function.natural.return_value = mock_payload

        test_tx_hash = "0xtxhash789"
        mock_rest_client.submit_transaction = AsyncMock(return_value=test_tx_hash)
        mock_rest_client.wait_for_transaction = AsyncMock()
        mock_rest_client.transaction_by_hash = AsyncMock(return_value={"events": []})

        # Test IOC flag
        self.async_run_with_timeout(
            self.tx_builder.place_order(
                market_id="BTC/USD",
                price=50000,
                size=1000,
                is_buy=True,
                is_ioc=True,
                is_post_only=False,
            )
        )

        # Test POST_ONLY flag
        self.async_run_with_timeout(
            self.tx_builder.place_order(
                market_id="BTC/USD",
                price=50000,
                size=1000,
                is_buy=True,
                is_ioc=False,
                is_post_only=True,
            )
        )

        # Verify transactions were submitted
        self.assertEqual(mock_rest_client.submit_transaction.call_count, 2)

    @patch("hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_transaction_builder.EntryFunction")
    @patch("hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_transaction_builder.RestClient")
    def test_place_order_error_handling(self, mock_rest_client_class, mock_entry_function):
        """Test error handling during order placement"""
        # Setup mocks
        mock_rest_client = AsyncMock()
        mock_rest_client_class.return_value = mock_rest_client

        # Mock EntryFunction.natural
        mock_payload = MagicMock()
        mock_entry_function.natural.return_value = mock_payload

        # Mock transaction submission failure
        mock_rest_client.submit_transaction = AsyncMock(side_effect=Exception("Network error"))

        # Execute and verify exception is raised
        with self.assertRaises(Exception) as context:
            self.async_run_with_timeout(
                self.tx_builder.place_order(
                    market_id="BTC/USD",
                    price=50000,
                    size=1000,
                    is_buy=True,
                )
            )

        self.assertIn("Network error", str(context.exception))

    @patch("hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_transaction_builder.EntryFunction")
    @patch("hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_transaction_builder.RestClient")
    def test_cancel_order_success(self, mock_rest_client_class, mock_entry_function):
        """Test successful order cancellation"""
        # Setup mocks
        mock_rest_client = AsyncMock()
        mock_rest_client_class.return_value = mock_rest_client

        # Mock EntryFunction.natural
        mock_payload = MagicMock()
        mock_entry_function.natural.return_value = mock_payload

        test_tx_hash = "0xtxhash_cancel"
        mock_rest_client.submit_transaction = AsyncMock(return_value=test_tx_hash)
        mock_rest_client.wait_for_transaction = AsyncMock()

        # Execute
        tx_hash, timestamp = self.async_run_with_timeout(
            self.tx_builder.cancel_order(
                market_id="BTC/USD",
                order_id="order_12345",
            )
        )

        # Verify
        self.assertEqual(tx_hash, test_tx_hash)
        self.assertIsInstance(timestamp, float)
        self.assertGreater(timestamp, 0)

        # Verify EntryFunction.natural was called
        mock_entry_function.natural.assert_called_once()

        # Verify transaction was submitted and confirmed
        mock_rest_client.submit_transaction.assert_called_once()
        mock_rest_client.wait_for_transaction.assert_called_once_with(test_tx_hash)

    @patch("hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_transaction_builder.EntryFunction")
    @patch("hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_transaction_builder.RestClient")
    def test_cancel_order_error_handling(self, mock_rest_client_class, mock_entry_function):
        """Test error handling during order cancellation"""
        # Setup mocks
        mock_rest_client = AsyncMock()
        mock_rest_client_class.return_value = mock_rest_client

        # Mock EntryFunction.natural
        mock_payload = MagicMock()
        mock_entry_function.natural.return_value = mock_payload

        # Mock transaction submission failure
        mock_rest_client.submit_transaction = AsyncMock(side_effect=Exception("Transaction failed"))

        # Execute and verify exception is raised
        with self.assertRaises(Exception) as context:
            self.async_run_with_timeout(
                self.tx_builder.cancel_order(
                    market_id="BTC/USD",
                    order_id="order_12345",
                )
            )

        self.assertIn("Transaction failed", str(context.exception))

    def test_extract_order_id_from_events_success(self):
        """Test order ID extraction from transaction events"""
        test_order_id = "order_99999"
        txn_result = {
            "events": [
                {
                    "type": f"{self.test_package_address}::market::OrderPlaced",
                    "data": {
                        "order_id": test_order_id,
                    }
                }
            ]
        }

        order_id = self.tx_builder._extract_order_id_from_events(txn_result)
        self.assertEqual(order_id, test_order_id)

    def test_extract_order_id_from_events_alternative_format(self):
        """Test order ID extraction with alternative field name (orderId)"""
        test_order_id = "order_88888"
        txn_result = {
            "events": [
                {
                    "type": f"{self.test_package_address}::market::OrderPlaced",
                    "data": {
                        "orderId": test_order_id,  # camelCase variant
                    }
                }
            ]
        }

        order_id = self.tx_builder._extract_order_id_from_events(txn_result)
        self.assertEqual(order_id, test_order_id)

    def test_extract_order_id_from_events_not_found(self):
        """Test order ID extraction when no order ID in events"""
        txn_result = {
            "events": [
                {
                    "type": "some_other_event",
                    "data": {}
                }
            ]
        }

        order_id = self.tx_builder._extract_order_id_from_events(txn_result)
        self.assertIsNone(order_id)

    def test_extract_order_id_from_events_empty(self):
        """Test order ID extraction with empty events"""
        txn_result = {"events": []}

        order_id = self.tx_builder._extract_order_id_from_events(txn_result)
        self.assertIsNone(order_id)

    @patch("hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_transaction_builder.RestClient")
    def test_close(self, mock_rest_client_class):
        """Test closing the transaction builder"""
        # Setup mocks
        mock_rest_client = AsyncMock()
        mock_rest_client_class.return_value = mock_rest_client
        mock_rest_client.close = AsyncMock()

        # Initialize rest client
        self.async_run_with_timeout(self.tx_builder._get_rest_client())

        # Close
        self.async_run_with_timeout(self.tx_builder.close())

        # Verify
        mock_rest_client.close.assert_called_once()
        self.assertIsNone(self.tx_builder._rest_client)
