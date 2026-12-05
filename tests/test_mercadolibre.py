from unittest import mock

from scraper.adapters import mercadolibre as ml


def test_token_por_client_credentials(monkeypatch):
    ml._TOKEN.clear()
    monkeypatch.delenv("ML_TOKEN", raising=False)
    monkeypatch.setenv("ML_CLIENT_ID", "123"); monkeypatch.setenv("ML_CLIENT_SECRET", "abc")
    resp = mock.Mock(status_code=200); resp.json.return_value = {"access_token": "TOK"}
    with mock.patch.object(ml.requests, "post", return_value=resp) as post:
        assert ml.obtener_token() == "TOK" and ml.obtener_token() == "TOK"   # la segunda sale de la memoria
    assert post.call_count == 1 and post.call_args.kwargs["data"]["grant_type"] == "client_credentials"
    ml._TOKEN.clear()


def test_sin_credenciales_no_falla(monkeypatch):
    ml._TOKEN.clear()
    for k in ("ML_TOKEN", "ML_CLIENT_ID", "ML_CLIENT_SECRET"):
        monkeypatch.delenv(k, raising=False)
    assert ml.obtener_token() == "" and list(ml.scrapear({}, {"terminos": ["x"]})) == []
    ml._TOKEN.clear()
