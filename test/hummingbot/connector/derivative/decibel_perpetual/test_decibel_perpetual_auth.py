import unittest
from unittest.mock import MagicMock, patch

from hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_auth import DecibelPerpetualAuth


class TestDecibelPerpetualAuth(unittest.TestCase):
    def setUp(self):
        # Test private key (this is a dummy key for testing, not a real key)
        self.test_private_key = "0x1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef"  # noqa: mock

    @patch("hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_auth.Account")
    @patch("hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_auth.PrivateKey")
    def test_auth_initialization(self, mock_private_key_class, mock_account_class):
        """Test that auth initializes correctly with private key"""
        # Setup mocks
        mock_private_key = MagicMock()
        mock_private_key_class.from_hex.return_value = mock_private_key
        mock_private_key.hex.return_value = self.test_private_key.replace("0x", "")

        mock_account = MagicMock()
        mock_account_class.load_key.return_value = mock_account

        # Create auth instance
        auth = DecibelPerpetualAuth(self.test_private_key)

        # Verify private key is stored without 0x prefix
        self.assertEqual(auth._private_key_hex, self.test_private_key.replace("0x", ""))

        # Account should not be created yet (lazy initialization)
        self.assertIsNone(auth._account)

    @patch("hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_auth.Account")
    @patch("hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_auth.PrivateKey")
    def test_account_lazy_initialization(self, mock_private_key_class, mock_account_class):
        """Test that account is created lazily on first access"""
        # Setup mocks
        mock_private_key = MagicMock()
        mock_private_key_class.from_hex.return_value = mock_private_key
        mock_private_key.hex.return_value = self.test_private_key.replace("0x", "")

        mock_account = MagicMock()
        mock_account_class.load_key.return_value = mock_account
        mock_account.address.return_value = "0xtest_address"

        # Create auth instance
        auth = DecibelPerpetualAuth(self.test_private_key)

        # Access account property
        account = auth.account

        # Verify account was created
        self.assertIsNotNone(account)
        mock_private_key_class.from_hex.assert_called_once_with(self.test_private_key.replace("0x", ""))
        mock_account_class.load_key.assert_called_once()

    @patch("hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_auth.Account")
    @patch("hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_auth.PrivateKey")
    def test_address_property(self, mock_private_key_class, mock_account_class):
        """Test that address property returns correct address"""
        # Setup mocks
        mock_private_key = MagicMock()
        mock_private_key_class.from_hex.return_value = mock_private_key
        mock_private_key.hex.return_value = self.test_private_key.replace("0x", "")

        mock_account = MagicMock()
        mock_account_class.load_key.return_value = mock_account

        mock_address = MagicMock()
        mock_address.__str__ = MagicMock(return_value="0xtest_address_123")
        mock_account.address.return_value = mock_address

        # Create auth instance
        auth = DecibelPerpetualAuth(self.test_private_key)

        # Get address
        address = auth.address

        # Verify address is correct
        self.assertEqual(address, "0xtest_address_123")

    @patch("hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_auth.AccountAddress")
    @patch("hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_auth.Account")
    @patch("hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_auth.PrivateKey")
    def test_subaccount_address_derivation(self, mock_private_key_class, mock_account_class, mock_account_address_class):
        """Test that subaccount address is derived correctly"""
        # Setup mocks
        mock_private_key = MagicMock()
        mock_private_key_class.from_hex.return_value = mock_private_key
        mock_private_key.hex.return_value = self.test_private_key.replace("0x", "")

        mock_account = MagicMock()
        mock_account_class.load_key.return_value = mock_account
        mock_account.address.return_value = "0xmain_address"

        mock_subaccount = MagicMock()
        mock_subaccount.__str__ = MagicMock(return_value="0xsubaccount_address")
        mock_account_address_class.for_named_object.return_value = mock_subaccount

        # Create auth instance
        auth = DecibelPerpetualAuth(self.test_private_key)

        # Get subaccount address
        package_address = "0xpackage_address"
        subaccount_addr = auth.get_subaccount_address(package_address)

        # Verify subaccount address is correct
        self.assertEqual(subaccount_addr, "0xsubaccount_address")

        # Verify for_named_object was called with correct parameters
        mock_account_address_class.for_named_object.assert_called_once_with("0xmain_address", b"")

        # Verify subaccount address is cached
        subaccount_addr_2 = auth.get_subaccount_address(package_address)
        self.assertEqual(subaccount_addr, subaccount_addr_2)
        # Should still be called only once (cached)
        self.assertEqual(mock_account_address_class.for_named_object.call_count, 1)

    @patch("hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_auth.Account")
    @patch("hummingbot.connector.derivative.decibel_perpetual.decibel_perpetual_auth.PrivateKey")
    def test_private_key_without_0x_prefix(self, mock_private_key_class, mock_account_class):
        """Test that private key works without 0x prefix"""
        # Setup mocks
        mock_private_key = MagicMock()
        mock_private_key_class.from_hex.return_value = mock_private_key
        mock_private_key.hex.return_value = self.test_private_key.replace("0x", "")

        mock_account = MagicMock()
        mock_account_class.load_key.return_value = mock_account

        # Create auth instance without 0x prefix
        auth = DecibelPerpetualAuth(self.test_private_key.replace("0x", ""))

        # Verify private key is stored correctly
        self.assertEqual(auth._private_key_hex, self.test_private_key.replace("0x", ""))

        # Access account to trigger initialization
        _ = auth.account

        # Verify PrivateKey.from_hex was called with correct value
        mock_private_key_class.from_hex.assert_called_once_with(self.test_private_key.replace("0x", ""))
