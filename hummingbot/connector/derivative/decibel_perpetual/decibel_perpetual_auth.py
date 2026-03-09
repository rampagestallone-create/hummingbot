from typing import Optional

from aptos_sdk.account import Account
from aptos_sdk.account_address import AccountAddress
from aptos_sdk.ed25519 import PrivateKey


class DecibelPerpetualAuth:
    """
    Authentication class for Decibel Perpetual connector.

    Decibel uses Aptos blockchain for authentication. Orders are placed as on-chain transactions,
    not REST API calls. This class manages the Aptos account and provides helper methods.
    """

    def __init__(self, private_key: str):
        """
        Initialize authentication with Aptos private key.

        :param private_key: Hex-encoded private key (with or without 0x prefix)
        """
        self._private_key_hex = private_key.replace("0x", "").replace("0X", "")
        self._account: Optional[Account] = None
        self._subaccount_addr: Optional[str] = None

    @property
    def account(self) -> Account:
        """
        Get the Aptos account instance.
        Lazy initialization to avoid creating account on import.
        """
        if self._account is None:
            private_key = PrivateKey.from_hex(self._private_key_hex)
            self._account = Account.load_key(private_key.hex())
        return self._account

    @property
    def address(self) -> str:
        """
        Get the account address (0x... format).
        """
        return str(self.account.address())

    def get_subaccount_address(self, package_address: str) -> str:
        """
        Get the primary subaccount address for this account.

        In Decibel, all trading operations are done through subaccounts.
        The primary subaccount is derived from the main account address.

        :param package_address: The Decibel package address on Aptos
        :return: The subaccount address
        """
        if self._subaccount_addr is None:
            # Derive primary subaccount address
            # Format: AccountAddress.for_named_object(creator, seed)
            creator = self.account.address()
            # Primary subaccount uses empty seed (b"")
            seed = b""
            subaccount = AccountAddress.for_named_object(creator, seed)
            self._subaccount_addr = str(subaccount)

        return self._subaccount_addr

    def sign_transaction(self, transaction) -> any:
        """
        Sign a transaction with the account's private key.

        This is a wrapper around Aptos SDK's signing functionality.
        The actual signing is done by the SDK.

        :param transaction: The transaction to sign
        :return: The signed transaction authenticator
        """
        return transaction.sign(self.account.private_key)
