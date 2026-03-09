import asyncio
import unittest
from decimal import Decimal
from typing import Awaitable
from unittest.mock import patch

from bidict import bidict

from hummingbot.connector.derivative.decibel_perpetual import decibel_perpetual_constants as CONSTANTS
from hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_derivative import DecibelPerpetualDerivative
from hummingbot.core.data_type.common import OrderType, PositionMode, TradeType


class TestDecibelPerpetualDerivative(unittest.TestCase):
    def setUp(self):
        self.test_private_key = "0x1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef"  # noqa: mock
        self.test_api_key = "test_api_key_123"
        self.trading_pairs = ["BTC-USD", "ETH-USD"]

        self.connector = DecibelPerpetualDerivative(
            decibel_perpetual_private_key=self.test_private_key,
            decibel_perpetual_api_key=self.test_api_key,
            trading_pairs=self.trading_pairs,
            trading_required=True,
            domain=CONSTANTS.DEFAULT_DOMAIN,
        )

    def async_run_with_timeout(self, coroutine: Awaitable, timeout: float = 1):
        ret = asyncio.get_event_loop().run_until_complete(asyncio.wait_for(coroutine, timeout))
        return ret

    def test_initialization(self):
        """Test that connector initializes correctly"""
        self.assertEqual(self.connector._private_key, self.test_private_key)
        self.assertEqual(self.connector._api_key, self.test_api_key)
        self.assertEqual(self.connector._domain, CONSTANTS.DEFAULT_DOMAIN)
        self.assertEqual(self.connector._trading_pairs, self.trading_pairs)
        # Auth is created during initialization (for web assistants factory)
        self.assertIsNotNone(self.connector._auth)
        self.assertIsNone(self.connector._package_address)

    def test_name_property(self):
        """Test that name property returns domain"""
        self.assertEqual(self.connector.name, CONSTANTS.DEFAULT_DOMAIN)

    def test_authenticator_lazy_initialization(self):
        """Test that authenticator is created during initialization"""
        # Auth is created during initialization (for web assistants factory)
        self.assertIsNotNone(self.connector._auth)
        # Second access should return same instance
        auth = self.connector.authenticator
        auth2 = self.connector.authenticator
        self.assertEqual(auth, auth2)

    def test_rate_limits(self):
        """Test that rate limits are correctly configured

        Note: All Decibel API requests require an API key.
        Rate limit: 200 requests per 30 seconds (400 per minute).
        """
        rate_limits = self.connector.rate_limits_rules
        self.assertEqual(rate_limits, CONSTANTS.RATE_LIMITS)

        # Verify the main limit is 400 per minute
        main_limit = next(rl for rl in rate_limits if rl.limit_id == CONSTANTS.DECIBEL_LIMIT_ID)
        self.assertEqual(main_limit.limit, 400)
        self.assertEqual(main_limit.time_interval, 60)

    def test_get_package_address_mainnet(self):
        """Test package address for mainnet"""
        package_addr = self.async_run_with_timeout(self.connector.get_package_address())
        self.assertEqual(package_addr, CONSTANTS.MAINNET_PACKAGE)

    def test_get_package_address_testnet(self):
        """Test package address for testnet"""
        connector_testnet = DecibelPerpetualDerivative(
            decibel_perpetual_private_key=self.test_private_key,
            trading_pairs=self.trading_pairs,
            domain=CONSTANTS.TESTNET_DOMAIN,
        )
        package_addr = self.async_run_with_timeout(connector_testnet.get_package_address())
        self.assertEqual(package_addr, CONSTANTS.TESTNET_PACKAGE)

    def test_supported_order_types(self):
        """Test supported order types"""
        order_types = self.connector.supported_order_types()
        self.assertIn(OrderType.LIMIT, order_types)
        self.assertIn(OrderType.LIMIT_MAKER, order_types)
        self.assertNotIn(OrderType.MARKET, order_types)

    def test_supported_position_modes(self):
        """Test supported position modes"""
        position_modes = self.connector.supported_position_modes()
        self.assertEqual(len(position_modes), 1)
        self.assertEqual(position_modes[0], PositionMode.ONEWAY)

    def test_get_buy_collateral_token(self):
        """Test buy collateral token"""
        token = self.connector.get_buy_collateral_token("BTC-USD")
        self.assertEqual(token, "USDC")

    def test_get_sell_collateral_token(self):
        """Test sell collateral token"""
        token = self.connector.get_sell_collateral_token("BTC-USD")
        self.assertEqual(token, "USDC")

    def test_create_trading_pair_symbol_map(self):
        """Test trading pair symbol map creation"""
        exchange_info = {
            "markets": [
                {"market": "BTC/USD"},
                {"market": "ETH/USD"},
                {"market": "SOL/USD"},
            ]
        }

        mapping = self.async_run_with_timeout(
            self.connector._create_trading_pair_symbol_map(exchange_info)
        )

        self.assertIsInstance(mapping, bidict)
        self.assertEqual(mapping["BTC/USD"], "BTC-USD")
        self.assertEqual(mapping["ETH/USD"], "ETH-USD")
        self.assertEqual(mapping["SOL/USD"], "SOL-USD")

        # Test reverse mapping
        self.assertEqual(mapping.inverse["BTC-USD"], "BTC/USD")

    def test_convert_price_to_chain_units(self):
        """Test price conversion to chain units"""
        # Setup market info
        self.connector._market_info["BTC-USD"] = {"px_decimals": 1}

        price = Decimal("50000.5")
        chain_price = self.connector._convert_price_to_chain_units("BTC-USD", price)

        # 50000.5 * 10^1 = 500005
        self.assertEqual(chain_price, 500005)

    def test_convert_size_to_chain_units(self):
        """Test size conversion to chain units"""
        # Setup market info
        self.connector._market_info["BTC-USD"] = {"sz_decimals": 3}

        size = Decimal("1.234")
        chain_size = self.connector._convert_size_to_chain_units("BTC-USD", size)

        # 1.234 * 10^3 = 1234
        self.assertEqual(chain_size, 1234)

    def test_get_fee_maker(self):
        """Test fee calculation for maker orders"""
        fee = self.connector._get_fee(
            base_currency="BTC",
            quote_currency="USD",
            order_type=OrderType.LIMIT_MAKER,
            order_side=TradeType.BUY,
            amount=Decimal("1"),
            price=Decimal("50000"),
            is_maker=True,
        )

        # Verify fee object is returned
        self.assertIsNotNone(fee)
        # build_trade_fee uses the connector's fee schema
        # We can't directly check the amount without knowing the schema

    def test_get_fee_taker(self):
        """Test fee calculation for taker orders"""
        fee = self.connector._get_fee(
            base_currency="BTC",
            quote_currency="USD",
            order_type=OrderType.LIMIT,
            order_side=TradeType.BUY,
            amount=Decimal("1"),
            price=Decimal("50000"),
            is_maker=False,
        )

        # Verify fee object is returned
        self.assertIsNotNone(fee)

    @patch("hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_derivative.DecibelPerpetualDerivative._api_request")
    def test_update_balances(self, mock_api_request):
        """Test balance update from API"""
        mock_api_request.return_value = {
            "total_balance": 10000.0,
            "available_balance": 9500.0,
            "margin_used": 500.0,
        }

        self.async_run_with_timeout(self.connector._update_balances())

        self.assertEqual(self.connector._account_balances["USDC"], Decimal("10000.0"))
        self.assertEqual(self.connector._account_available_balances["USDC"], Decimal("9500.0"))

    @patch("hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_derivative.DecibelPerpetualDerivative._api_request")
    def test_update_positions(self, mock_api_request):
        """Test position update from API"""
        mock_api_request.return_value = {
            "positions": [
                {
                    "market": "BTC/USD",
                    "size": 1.5,
                    "entry_price": 50000.0,
                    "unrealized_pnl": 1500.0,
                    "leverage": 10.0,
                }
            ]
        }

        # Setup trading pair map
        self.connector._trading_pair_symbol_map = bidict({"BTC/USD": "BTC-USD"})

        self.async_run_with_timeout(self.connector._update_positions())

        # Verify position was set using the proper API
        positions = self.connector.account_positions
        self.assertIn("BTC-USD", positions)
        position = positions["BTC-USD"]
        self.assertEqual(position.amount, Decimal("1.5"))
        self.assertEqual(position.entry_price, Decimal("50000.0"))
