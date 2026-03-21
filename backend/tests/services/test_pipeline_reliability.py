"""Integration tests for pipeline reliability features."""
import asyncio
import uuid

import pytest

from app.services.pipeline import classify_error, PipelineAlreadyRunningError


class TestClassifyError:
    def test_timeout_errors(self):
        assert classify_error(TimeoutError()) == "transient"
        assert classify_error(asyncio.TimeoutError()) == "transient"

    def test_rate_limit(self):
        assert classify_error(Exception("429 Too Many Requests")) == "transient"

    def test_server_errors(self):
        assert classify_error(Exception("502 Bad Gateway")) == "transient"
        assert classify_error(Exception("503 Service Unavailable")) == "transient"

    def test_bad_request_recoverable(self):
        e = Exception(
            "Error code: 400 - {'error': {'message': "
            "'This response_format type is unavailable'}}"
        )
        assert classify_error(e) == "recoverable"

    def test_auth_recoverable(self):
        assert classify_error(Exception("401 Unauthorized")) == "recoverable"

    def test_code_bugs_permanent(self):
        assert classify_error(TypeError("unexpected keyword")) == "permanent"
        assert classify_error(KeyError("missing_key")) == "permanent"

    def test_unknown_defaults_transient(self):
        assert classify_error(Exception("unknown error")) == "transient"


class TestPipelineAlreadyRunningError:
    def test_error_carries_run_id(self):
        run_id = uuid.uuid4()
        err = PipelineAlreadyRunningError(run_id)
        assert err.run_id == run_id
        assert str(run_id) in str(err)

    def test_is_exception(self):
        err = PipelineAlreadyRunningError(uuid.uuid4())
        assert isinstance(err, Exception)
