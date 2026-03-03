"""
Transaction builder for Decibel Perpetual on-chain operations.

Handles building, signing, and submitting Aptos transactions for:
- Order placement
- Order cancellation
- Other on-chain operations
"""

import time
from typing import Any, Dict, Optional, Tuple

from aptos_sdk.async_client import RestClient
from aptos_sdk.bcs import Serializer
from aptos_sdk.transactions import EntryFunction, TransactionArgument

from hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_auth import DecibelPerpetualAuth
from hummingbot.logger import HummingbotLogger


class DecibelPerpetualTransactionBuilder:
    """
    Builds and submits Aptos transactions for Decibel Perpetual operations.
    """

    _logger: Optional[HummingbotLogger] = None

    def __init__(
        self,
        auth: DecibelPerpetualAuth,
        package_address: str,
        fullnode_url: str,
    ):
        """
        Initialize transaction builder.

        :param auth: Authentication instance
        :param package_address: Decibel package address on Aptos
        :param fullnode_url: Aptos fullnode URL for transaction submission
        """
        self._auth = auth
        self._package_address = package_address
        self._fullnode_url = fullnode_url
        self._rest_client: Optional[RestClient] = None

    @classmethod
    def logger(cls) -> HummingbotLogger:
        if cls._logger is None:
            from hummingbot.logger import HummingbotLogger
            cls._logger = HummingbotLogger(__name__)
        return cls._logger

    async def _get_rest_client(self) -> RestClient:
        """Get or create Aptos REST client."""
        if self._rest_client is None:
            self._rest_client = RestClient(self._fullnode_url)
        return self._rest_client

    async def place_order(
        self,
        market_id: str,
        price: int,
        size: int,
        is_buy: bool,
        is_ioc: bool = False,
        is_post_only: bool = False,
        client_order_id: Optional[str] = None,
    ) -> Tuple[str, str, float]:
        """
        Place order on Decibel via on-chain transaction.

        :param market_id: Market identifier (e.g., "BTC/USD")
        :param price: Price in chain units (price * 10^px_decimals)
        :param size: Size in chain units (size * 10^sz_decimals)
        :param is_buy: True for buy, False for sell
        :param is_ioc: Immediate or Cancel flag
        :param is_post_only: Post-only (maker-only) flag
        :param client_order_id: Optional client order ID
        :return: (transaction_hash, exchange_order_id, timestamp)
        """
        try:
            rest_client = await self._get_rest_client()
            account = self._auth.account
            subaccount_addr = self._auth.get_subaccount_address(self._package_address)

            # Build order flags
            # Typical DEX order flags: 0x01 = IOC, 0x02 = POST_ONLY, 0x04 = REDUCE_ONLY
            flags = 0
            if is_ioc:
                flags |= 0x01
            if is_post_only:
                flags |= 0x02

            # Build transaction payload
            # Format: package_address::module_name::function_name
            # Assuming Decibel uses: decibel::market::place_order
            payload = EntryFunction.natural(
                f"{self._package_address}::market",
                "place_order",
                [],  # Type arguments (if any)
                [
                    TransactionArgument(subaccount_addr, Serializer.struct),
                    TransactionArgument(market_id, Serializer.str),
                    TransactionArgument(price, Serializer.u64),
                    TransactionArgument(size, Serializer.u64),
                    TransactionArgument(is_buy, Serializer.bool),
                    TransactionArgument(flags, Serializer.u8),
                ],
            )

            # Submit transaction
            txn_hash = await rest_client.submit_transaction(account, payload)
            self.logger().info(f"Submitted order transaction: {txn_hash}")

            # Wait for transaction confirmation
            await rest_client.wait_for_transaction(txn_hash)
            timestamp = time.time()

            # Get transaction details to extract order ID
            txn_result = await rest_client.transaction_by_hash(txn_hash)

            # Extract order ID from transaction events
            # Decibel should emit an OrderPlaced event with order_id
            order_id = self._extract_order_id_from_events(txn_result)

            if not order_id:
                # Fallback: use transaction hash as order ID
                order_id = txn_hash
                self.logger().warning(f"Could not extract order ID from events, using tx hash: {txn_hash}")

            return txn_hash, order_id, timestamp

        except Exception as e:
            self.logger().error(f"Error placing order: {e}", exc_info=True)
            raise

    async def cancel_order(
        self,
        market_id: str,
        order_id: str,
    ) -> Tuple[str, float]:
        """
        Cancel order on Decibel via on-chain transaction.

        :param market_id: Market identifier
        :param order_id: Order ID to cancel
        :return: (transaction_hash, timestamp)
        """
        try:
            rest_client = await self._get_rest_client()
            account = self._auth.account
            subaccount_addr = self._auth.get_subaccount_address(self._package_address)

            # Build transaction payload
            # Assuming Decibel uses: decibel::market::cancel_order
            payload = EntryFunction.natural(
                f"{self._package_address}::market",
                "cancel_order",
                [],  # Type arguments
                [
                    TransactionArgument(subaccount_addr, Serializer.struct),
                    TransactionArgument(market_id, Serializer.str),
                    TransactionArgument(order_id, Serializer.str),
                ],
            )

            # Submit transaction
            txn_hash = await rest_client.submit_transaction(account, payload)
            self.logger().info(f"Submitted cancel transaction: {txn_hash}")

            # Wait for confirmation
            await rest_client.wait_for_transaction(txn_hash)
            timestamp = time.time()

            return txn_hash, timestamp

        except Exception as e:
            self.logger().error(f"Error cancelling order: {e}", exc_info=True)
            raise

    def _extract_order_id_from_events(self, txn_result: Dict[str, Any]) -> Optional[str]:
        """
        Extract order ID from transaction events.

        Decibel should emit events like:
        {
            "type": "0x{package}::market::OrderPlaced",
            "data": {
                "order_id": "123456",
                ...
            }
        }
        """
        try:
            events = txn_result.get("events", [])
            for event in events:
                event_type = event.get("type", "")
                if "OrderPlaced" in event_type or "order_placed" in event_type.lower():
                    data = event.get("data", {})
                    order_id = data.get("order_id") or data.get("orderId")
                    if order_id:
                        return str(order_id)
        except Exception as e:
            self.logger().warning(f"Error extracting order ID from events: {e}")

        return None

    async def close(self):
        """Close the REST client."""
        if self._rest_client:
            await self._rest_client.close()
            self._rest_client = None
