"""Claude-backed extraction of summaries, decisions, action items and sentiment."""

import logging
from dataclasses import dataclass
from datetime import date
from typing import Protocol

from app.config import get_settings
from app.llm.prompts import SYSTEM_PROMPT, build_user_prompt, format_transcript
from app.llm.schemas import MeetingInsights

log = logging.getLogger(__name__)

FALLBACK_BETA = "server-side-fallback-2026-07-01"


class InsightsError(RuntimeError):
    pass


@dataclass
class InsightsResult:
    insights: MeetingInsights
    model: str
    usage: dict


class InsightsExtractor(Protocol):
    async def extract(
        self,
        segments: list[dict],
        meeting_date: date | None,
        title: str | None = None,
        speaker_names: dict[str, str] | None = None,
    ) -> InsightsResult: ...


class ClaudeInsightsExtractor:
    def __init__(
        self, model: str | None = None, effort: str | None = None, max_tokens: int | None = None
    ) -> None:
        import anthropic

        s = get_settings()
        self.client = anthropic.AsyncAnthropic()
        self.model = model or s.insights_model
        self.effort = effort or s.insights_effort
        self.max_tokens = max_tokens or s.insights_max_tokens

    async def extract(
        self,
        segments: list[dict],
        meeting_date: date | None,
        title: str | None = None,
        speaker_names: dict[str, str] | None = None,
    ) -> InsightsResult:
        import anthropic

        if not segments:
            raise InsightsError("transcript is empty")
        prompt = build_user_prompt(format_transcript(segments), meeting_date, title, speaker_names)
        try:
            response = await self.client.beta.messages.parse(
                model=self.model,
                max_tokens=self.max_tokens,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": prompt}],
                output_format=MeetingInsights,
                output_config={"effort": self.effort},
                # On a safety decline, the API re-runs the request on a fallback model.
                betas=[FALLBACK_BETA],
                fallbacks="default",
            )
        except anthropic.AuthenticationError as exc:
            raise InsightsError(
                "Claude credentials missing or invalid: set ANTHROPIC_API_KEY"
            ) from exc
        except anthropic.RateLimitError as exc:
            raise InsightsError("Claude rate limit reached; try again shortly") from exc
        except anthropic.APIStatusError as exc:
            raise InsightsError(f"Claude API error {exc.status_code}: {exc.message}") from exc
        except anthropic.APIConnectionError as exc:
            raise InsightsError("could not reach the Claude API") from exc

        if response.stop_reason == "refusal":
            category = getattr(response.stop_details, "category", None)
            raise InsightsError(f"Claude declined to analyse this meeting ({category})")
        if response.stop_reason == "max_tokens":
            raise InsightsError("Claude output was cut off; raise ACI_INSIGHTS_MAX_TOKENS")
        if response.parsed_output is None:
            raise InsightsError("Claude returned no structured output")

        usage = {
            "input_tokens": response.usage.input_tokens,
            "output_tokens": response.usage.output_tokens,
        }
        log.info("insights extracted with %s (request %s)", response.model, response._request_id)
        return InsightsResult(insights=response.parsed_output, model=response.model, usage=usage)
