import pytest

from app.services.cost_service import CostService, TokenPricing


def test_uncached_input_cost():
    result = CostService().calculate(
        input_tokens=1_000_000,
        cached_input_tokens=0,
        output_tokens=0,
        reasoning_tokens=0,
    )

    assert result.ai_token_cost_microusd == 100_000


def test_cached_input_uses_lower_rate():
    result = CostService().calculate(
        input_tokens=1_000_000,
        cached_input_tokens=1_000_000,
        output_tokens=0,
        reasoning_tokens=0,
    )

    assert result.ai_token_cost_microusd == 10_000


def test_output_cost_includes_reasoning_without_double_counting():
    result = CostService().calculate(
        input_tokens=0,
        cached_input_tokens=0,
        output_tokens=1_000_000,
        reasoning_tokens=400_000,
    )

    assert result.ai_token_cost_microusd == 500_000


def test_mixed_token_cost():
    result = CostService().calculate(
        input_tokens=1_000_000,
        cached_input_tokens=250_000,
        output_tokens=500_000,
        reasoning_tokens=100_000,
    )

    assert result.ai_token_cost_microusd == 327_500


def test_fractional_micro_dollar_cost_rounds_up():
    result = CostService().calculate(
        input_tokens=1,
        cached_input_tokens=0,
        output_tokens=0,
        reasoning_tokens=0,
    )

    assert result.ai_token_cost_microusd == 1


def test_api_call_cost_is_separate_from_token_cost():
    result = CostService().calculate(
        api_calls=3,
        input_tokens=0,
        cached_input_tokens=0,
        output_tokens=0,
        reasoning_tokens=0,
    )

    assert result.api_usage_cost_microusd == 3_000
    assert result.ai_token_cost_microusd == 0
    assert result.total_cost_microusd == 3_000


def test_custom_pricing_can_be_injected():
    pricing = TokenPricing(api_call_cost_microusd=2_000)
    result = CostService(pricing).calculate(
        api_calls=2,
        input_tokens=0,
        cached_input_tokens=0,
        output_tokens=0,
        reasoning_tokens=0,
    )

    assert result.api_usage_cost_microusd == 4_000


@pytest.mark.parametrize(
    "values",
    [
        {
            "input_tokens": -1,
            "cached_input_tokens": 0,
            "output_tokens": 0,
            "reasoning_tokens": 0,
        },
        {
            "input_tokens": 10,
            "cached_input_tokens": 11,
            "output_tokens": 0,
            "reasoning_tokens": 0,
        },
        {
            "input_tokens": 0,
            "cached_input_tokens": 0,
            "output_tokens": 10,
            "reasoning_tokens": 11,
        },
    ],
)
def test_invalid_token_values_are_rejected(values):
    with pytest.raises(ValueError):
        CostService().calculate(**values)
