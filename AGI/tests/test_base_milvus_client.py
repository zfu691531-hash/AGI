from types import SimpleNamespace
from unittest.mock import Mock

from Base.Client import milvusClient as milvus_client_module


def test_milvus_client_uses_configured_connection_timeout(monkeypatch):
    client = Mock()
    constructor = Mock(return_value=client)
    monkeypatch.setattr(milvus_client_module, "MilvusClient", constructor)
    monkeypatch.setattr(
        milvus_client_module,
        "settings",
        SimpleNamespace(
            milvus=SimpleNamespace(
                uri="http://127.0.0.1:19530",
                host=None,
                port=19530,
                secure=False,
                user=None,
                password=None,
                database="default",
                timeout=2,
            )
        ),
    )
    monkeypatch.setattr(milvus_client_module.MilvusClientSingleton, "_instance", None)
    monkeypatch.setattr(milvus_client_module.MilvusClientSingleton, "_client", None)

    wrapper = milvus_client_module.MilvusClientSingleton()

    constructor.assert_called_once_with(
        uri="http://127.0.0.1:19530",
        token=None,
        db_name="default",
        timeout=2,
    )
    assert wrapper.get_client() is client
