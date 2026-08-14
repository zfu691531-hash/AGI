"""Minimal macOS Keychain credential store without exposing secrets in argv."""

from __future__ import annotations

import ctypes
import os
import sys
from collections.abc import MutableMapping
from typing import Protocol


ERR_SEC_ITEM_NOT_FOUND = -25300
KEYCHAIN_SERVICE = "com.sophie.desktop.model-provider"
PROVIDER_SECRET_ACCOUNTS = {
    "MY_DASHSCOPE_API_KEY": "qwen",
    "DEEPSEEK_API_KEY": "deepseek",
}
_HYDRATED_ENV_KEYS: set[str] = set()


class CredentialStoreError(RuntimeError):
    pass


class CredentialStore(Protocol):
    @property
    def available(self) -> bool: ...

    def get(self, account: str) -> str | None: ...

    def set(self, account: str, secret: str) -> None: ...

    def delete(self, account: str) -> None: ...


class UnavailableCredentialStore:
    available = False

    def get(self, account: str) -> str | None:
        del account
        return None

    def set(self, account: str, secret: str) -> None:
        del account, secret
        raise CredentialStoreError("keychain_unavailable")

    def delete(self, account: str) -> None:
        del account


class MacOSKeychainCredentialStore:
    """Store generic passwords via Security.framework, never a shell command."""

    def __init__(self) -> None:
        self._security = None
        self._core = None
        if sys.platform != "darwin":
            return
        try:
            self._security = ctypes.CDLL(
                "/System/Library/Frameworks/Security.framework/Security"
            )
            self._core = ctypes.CDLL(
                "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
            )
            self._configure_functions()
        except OSError:
            self._security = None
            self._core = None

    @property
    def available(self) -> bool:
        return self._security is not None and self._core is not None

    def get(self, account: str) -> str | None:
        self._require_available()
        service, account_value = self._encoded_names(account)
        length = ctypes.c_uint32()
        data = ctypes.c_void_p()
        item = ctypes.c_void_p()
        status = self._security.SecKeychainFindGenericPassword(
            None,
            len(service),
            service,
            len(account_value),
            account_value,
            ctypes.byref(length),
            ctypes.byref(data),
            ctypes.byref(item),
        )
        if status == ERR_SEC_ITEM_NOT_FOUND:
            return None
        self._raise_for_status(status)
        try:
            return ctypes.string_at(data, length.value).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise CredentialStoreError("invalid_keychain_secret") from exc
        finally:
            if data:
                self._security.SecKeychainItemFreeContent(None, data)
            if item:
                self._core.CFRelease(item)

    def set(self, account: str, secret: str) -> None:
        self._require_available()
        service, account_value = self._encoded_names(account)
        secret_value = secret.encode("utf-8")
        item = ctypes.c_void_p()
        status = self._security.SecKeychainFindGenericPassword(
            None,
            len(service),
            service,
            len(account_value),
            account_value,
            None,
            None,
            ctypes.byref(item),
        )
        if status == ERR_SEC_ITEM_NOT_FOUND:
            status = self._security.SecKeychainAddGenericPassword(
                None,
                len(service),
                service,
                len(account_value),
                account_value,
                len(secret_value),
                secret_value,
                None,
            )
            self._raise_for_status(status)
            return
        self._raise_for_status(status)
        try:
            status = self._security.SecKeychainItemModifyAttributesAndData(
                item,
                None,
                len(secret_value),
                secret_value,
            )
            self._raise_for_status(status)
        finally:
            if item:
                self._core.CFRelease(item)

    def delete(self, account: str) -> None:
        self._require_available()
        service, account_value = self._encoded_names(account)
        item = ctypes.c_void_p()
        status = self._security.SecKeychainFindGenericPassword(
            None,
            len(service),
            service,
            len(account_value),
            account_value,
            None,
            None,
            ctypes.byref(item),
        )
        if status == ERR_SEC_ITEM_NOT_FOUND:
            return
        self._raise_for_status(status)
        try:
            self._raise_for_status(self._security.SecKeychainItemDelete(item))
        finally:
            if item:
                self._core.CFRelease(item)

    def _configure_functions(self) -> None:
        security = self._security
        security.SecKeychainFindGenericPassword.restype = ctypes.c_int32
        security.SecKeychainFindGenericPassword.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_char_p,
            ctypes.c_uint32,
            ctypes.c_char_p,
            ctypes.POINTER(ctypes.c_uint32),
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_void_p),
        ]
        security.SecKeychainAddGenericPassword.restype = ctypes.c_int32
        security.SecKeychainAddGenericPassword.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_char_p,
            ctypes.c_uint32,
            ctypes.c_char_p,
            ctypes.c_uint32,
            ctypes.c_char_p,
            ctypes.POINTER(ctypes.c_void_p),
        ]
        security.SecKeychainItemModifyAttributesAndData.restype = ctypes.c_int32
        security.SecKeychainItemModifyAttributesAndData.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_char_p,
        ]
        security.SecKeychainItemDelete.restype = ctypes.c_int32
        security.SecKeychainItemDelete.argtypes = [ctypes.c_void_p]
        security.SecKeychainItemFreeContent.restype = ctypes.c_int32
        security.SecKeychainItemFreeContent.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self._core.CFRelease.argtypes = [ctypes.c_void_p]

    @staticmethod
    def _encoded_names(account: str) -> tuple[bytes, bytes]:
        if not account or len(account) > 160:
            raise CredentialStoreError("invalid_keychain_account")
        return KEYCHAIN_SERVICE.encode("utf-8"), account.encode("utf-8")

    def _require_available(self) -> None:
        if not self.available:
            raise CredentialStoreError("keychain_unavailable")

    @staticmethod
    def _raise_for_status(status: int) -> None:
        if status != 0:
            raise CredentialStoreError(f"keychain_operation_failed:{status}")


def was_hydrated_from_keychain(environment_key: str) -> bool:
    return environment_key in _HYDRATED_ENV_KEYS


def mark_hydrated_from_keychain(environment_key: str) -> None:
    _HYDRATED_ENV_KEYS.add(environment_key)


def clear_hydrated_key(environment_key: str) -> None:
    _HYDRATED_ENV_KEYS.discard(environment_key)


def hydrate_provider_credentials(
    store: CredentialStore | None = None,
    environment: MutableMapping[str, str] | None = None,
) -> set[str]:
    """Load missing provider secrets into this process before settings import."""
    credential_store = store or MacOSKeychainCredentialStore()
    values = environment if environment is not None else os.environ
    hydrated: set[str] = set()
    if not credential_store.available:
        return hydrated
    for environment_key, account in PROVIDER_SECRET_ACCOUNTS.items():
        if environment_key in values:
            continue
        try:
            secret = credential_store.get(account)
        except CredentialStoreError:
            continue
        if secret:
            values[environment_key] = secret
            mark_hydrated_from_keychain(environment_key)
            hydrated.add(environment_key)
    return hydrated
