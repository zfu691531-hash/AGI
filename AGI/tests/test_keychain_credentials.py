from Sophie.settings.keychain import (
    clear_hydrated_key,
    hydrate_provider_credentials,
    was_hydrated_from_keychain,
)


def test_keychain_hydration_only_fills_missing_process_secrets():
    class MemoryCredentialStore:
        available = True

        def get(self, account):
            return {"qwen": "keychain-qwen", "deepseek": "keychain-deepseek"}.get(account)

        def set(self, account, secret):
            raise AssertionError((account, secret))

        def delete(self, account):
            raise AssertionError(account)

    environment = {"DEEPSEEK_API_KEY": "externally-managed"}
    try:
        hydrated = hydrate_provider_credentials(MemoryCredentialStore(), environment)

        assert hydrated == {"MY_DASHSCOPE_API_KEY"}
        assert environment["MY_DASHSCOPE_API_KEY"] == "keychain-qwen"
        assert environment["DEEPSEEK_API_KEY"] == "externally-managed"
        assert was_hydrated_from_keychain("MY_DASHSCOPE_API_KEY")
        assert not was_hydrated_from_keychain("DEEPSEEK_API_KEY")
    finally:
        clear_hydrated_key("MY_DASHSCOPE_API_KEY")
