from dataclasses import dataclass

MICRO_USD_PER_USD = 1_000_000
TOKENS_PER_MILLION = 1_000_000


@dataclass(frozen=True)
class CostBreakdown:
    api_usage_cost_microusd: int
    ai_token_cost_microusd: int
    total_cost_microusd: int


@dataclass(frozen=True)
class TokenPricing:
    # Project-configured illustrative token rates.
    # Rates are expressed as micro-USD per one million tokens.
    input_micro_usd_per_million: int = 100_000
    cached_input_micro_usd_per_million: int = 10_000
    output_micro_usd_per_million: int = 500_000

    # Project-defined API metering charge: $0.001 per API call.
    api_call_cost_microusd: int = 1_000


class CostService:
    def __init__(self, pricing: TokenPricing | None = None):
        self.pricing = pricing or TokenPricing()

    @staticmethod
    def _round_up_micro_usd(numerator: int) -> int:
        return (
            numerator + TOKENS_PER_MILLION - 1
        ) // TOKENS_PER_MILLION

    def calculate(
        self,
        *,
        api_calls: int = 1,
        input_tokens: int,
        cached_input_tokens: int,
        output_tokens: int,
        reasoning_tokens: int,
    ) -> CostBreakdown:
        values = {
            "api_calls": api_calls,
            "input_tokens": input_tokens,
            "cached_input_tokens": cached_input_tokens,
            "output_tokens": output_tokens,
            "reasoning_tokens": reasoning_tokens,
        }

        for name, value in values.items():
            if not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer.")

        if cached_input_tokens > input_tokens:
            raise ValueError("Cached input tokens cannot exceed input tokens.")

        if reasoning_tokens > output_tokens:
            raise ValueError("Reasoning tokens cannot exceed output tokens.")

        uncached_input_tokens = input_tokens - cached_input_tokens

        token_cost_numerator = (
            uncached_input_tokens
            * self.pricing.input_micro_usd_per_million
            + cached_input_tokens
            * self.pricing.cached_input_micro_usd_per_million
            + output_tokens
            * self.pricing.output_micro_usd_per_million
        )

        ai_token_cost = self._round_up_micro_usd(
            token_cost_numerator
        )

        api_usage_cost = (
            api_calls * self.pricing.api_call_cost_microusd
        )

        return CostBreakdown(
            api_usage_cost_microusd=api_usage_cost,
            ai_token_cost_microusd=ai_token_cost,
            total_cost_microusd=api_usage_cost + ai_token_cost,
        )
