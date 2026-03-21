from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.services.langfuse_service import LangfuseService, RunCosts, StageCost


def _make_settings(**overrides):
    defaults = {
        "langfuse_public_key": "",
        "langfuse_secret_key": "",
        "langfuse_host": "https://cloud.langfuse.com",
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def _make_observation(name, model, input_tokens, output_tokens, total_cost):
    return SimpleNamespace(
        name=name,
        model=model,
        usage=SimpleNamespace(input=input_tokens, output=output_tokens),
        total_cost=total_cost,
    )


def _make_trace(trace_id):
    return SimpleNamespace(id=trace_id)


class TestLangfuseServiceNotConfigured:
    """When Langfuse keys are not set, the service should return empty results."""

    def test_returns_empty_when_not_configured(self):
        with patch("app.services.langfuse_service.settings", _make_settings()):
            service = LangfuseService()
            result = service.get_run_costs("run-123")

        assert result == RunCosts()
        assert result.stages == []
        assert result.total_tokens == 0
        assert result.total_cost_usd == 0.0


class TestLangfuseServiceNoTraces:
    """When Langfuse is configured but returns no traces."""

    def test_returns_empty_when_no_traces(self):
        fake_settings = _make_settings(
            langfuse_public_key="pk-test",
            langfuse_secret_key="sk-test",
        )
        with patch("app.services.langfuse_service.settings", fake_settings):
            with patch("langfuse.api.client.FernLangfuse"):
                service = LangfuseService()

        mock_client = MagicMock()
        mock_client.trace.list.return_value = SimpleNamespace(data=[])
        service._client = mock_client

        result = service.get_run_costs("run-456")

        assert result == RunCosts()
        assert result.stages == []
        mock_client.trace.list.assert_called_once_with(
            session_id="run-456", limit=100
        )


class TestLangfuseServiceAggregation:
    """Verify that observations are grouped by name with correct aggregation."""

    def test_aggregates_by_observation_name(self):
        fake_settings = _make_settings(
            langfuse_public_key="pk-test",
            langfuse_secret_key="sk-test",
        )
        with patch("app.services.langfuse_service.settings", fake_settings):
            with patch("langfuse.api.client.FernLangfuse"):
                service = LangfuseService()

        # Two traces, each with observations
        trace1 = _make_trace("trace-1")
        trace2 = _make_trace("trace-2")

        obs_trace1 = [
            _make_observation("stage1_filter", "deepseek-v3", 1000, 200, 0.005),
            _make_observation("stage2_cluster", "deepseek-v3", 2000, 500, 0.012),
            _make_observation("stage1_filter", "deepseek-v3", 800, 150, 0.004),
        ]
        obs_trace2 = [
            _make_observation("stage2_cluster", "qwen-plus", 3000, 600, 0.015),
            _make_observation("stage3_analysis", "deepseek-r1", 5000, 1000, 0.050),
        ]

        mock_client = MagicMock()
        mock_client.trace.list.return_value = SimpleNamespace(data=[trace1, trace2])
        mock_client.observations.list.side_effect = [
            SimpleNamespace(data=obs_trace1),
            SimpleNamespace(data=obs_trace2),
        ]
        service._client = mock_client

        result = service.get_run_costs("run-789")

        # Should have 3 stages, sorted alphabetically
        assert len(result.stages) == 3
        stage_names = [s.stage for s in result.stages]
        assert stage_names == ["stage1_filter", "stage2_cluster", "stage3_analysis"]

        # stage1_filter: 2 calls (1000+800 input, 200+150 output, 0.005+0.004 cost)
        s1 = result.stages[0]
        assert s1.stage == "stage1_filter"
        assert s1.prompt_tokens == 1800
        assert s1.completion_tokens == 350
        assert s1.total_tokens == 2150
        assert s1.cost_usd == pytest.approx(0.009)
        assert s1.call_count == 2
        assert s1.model == "deepseek-v3"

        # stage2_cluster: 2 calls (2000+3000 input, 500+600 output, 0.012+0.015 cost)
        s2 = result.stages[1]
        assert s2.stage == "stage2_cluster"
        assert s2.prompt_tokens == 5000
        assert s2.completion_tokens == 1100
        assert s2.total_tokens == 6100
        assert s2.cost_usd == pytest.approx(0.027)
        assert s2.call_count == 2
        # Last model written wins
        assert s2.model == "qwen-plus"

        # stage3_analysis: 1 call
        s3 = result.stages[2]
        assert s3.stage == "stage3_analysis"
        assert s3.prompt_tokens == 5000
        assert s3.completion_tokens == 1000
        assert s3.total_tokens == 6000
        assert s3.cost_usd == pytest.approx(0.050)
        assert s3.call_count == 1
        assert s3.model == "deepseek-r1"

        # Totals
        assert result.total_tokens == 2150 + 6100 + 6000
        assert result.total_cost_usd == pytest.approx(0.009 + 0.027 + 0.050)

        # Verify observations.list was called once per trace
        assert mock_client.observations.list.call_count == 2

    def test_handles_exception_gracefully(self):
        """When Langfuse API throws, return empty RunCosts."""
        fake_settings = _make_settings(
            langfuse_public_key="pk-test",
            langfuse_secret_key="sk-test",
        )
        with patch("app.services.langfuse_service.settings", fake_settings):
            with patch("langfuse.api.client.FernLangfuse"):
                service = LangfuseService()

        mock_client = MagicMock()
        mock_client.trace.list.side_effect = Exception("API timeout")
        service._client = mock_client

        result = service.get_run_costs("run-error")

        assert result == RunCosts()
        assert result.stages == []

    def test_handles_missing_usage_and_cost(self):
        """Observations with None usage or cost should be treated as zero."""
        fake_settings = _make_settings(
            langfuse_public_key="pk-test",
            langfuse_secret_key="sk-test",
        )
        with patch("app.services.langfuse_service.settings", fake_settings):
            with patch("langfuse.api.client.FernLangfuse"):
                service = LangfuseService()

        trace = _make_trace("trace-1")
        obs_no_usage = SimpleNamespace(
            name="stage1_filter",
            model="deepseek-v3",
            usage=None,
            total_cost=None,
        )

        mock_client = MagicMock()
        mock_client.trace.list.return_value = SimpleNamespace(data=[trace])
        mock_client.observations.list.return_value = SimpleNamespace(data=[obs_no_usage])
        service._client = mock_client

        result = service.get_run_costs("run-null")

        assert len(result.stages) == 1
        s = result.stages[0]
        assert s.prompt_tokens == 0
        assert s.completion_tokens == 0
        assert s.total_tokens == 0
        assert s.cost_usd == 0.0
        assert s.call_count == 1
