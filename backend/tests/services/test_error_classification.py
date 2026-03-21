import asyncio
from app.services.pipeline import classify_error


def test_timeout_is_transient():
    assert classify_error(TimeoutError("read timed out")) == "transient"


def test_asyncio_timeout_is_transient():
    assert classify_error(asyncio.TimeoutError()) == "transient"


def test_connection_error_is_transient():
    assert classify_error(ConnectionError("refused")) == "transient"


def test_rate_limit_is_transient():
    assert classify_error(Exception("Error 429: rate limit exceeded")) == "transient"


def test_server_error_502_is_transient():
    assert classify_error(Exception("502 Bad Gateway")) == "transient"


def test_server_error_503_is_transient():
    assert classify_error(Exception("503 Service Unavailable")) == "transient"


def test_bad_request_is_recoverable():
    assert classify_error(Exception("Error code: 400 - response_format type is unavailable")) == "recoverable"


def test_auth_401_is_recoverable():
    assert classify_error(Exception("401 Unauthorized")) == "recoverable"


def test_auth_403_is_recoverable():
    assert classify_error(Exception("403 Forbidden")) == "recoverable"


def test_type_error_is_permanent():
    assert classify_error(TypeError("unexpected keyword")) == "permanent"


def test_key_error_is_permanent():
    assert classify_error(KeyError("missing_key")) == "permanent"


def test_value_error_is_permanent():
    assert classify_error(ValueError("invalid value")) == "permanent"


def test_unknown_defaults_to_transient():
    assert classify_error(Exception("something weird")) == "transient"
