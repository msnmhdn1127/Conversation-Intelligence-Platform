"""Claude as an evaluation judge: item matching and summary rubric scores."""

import json

from pydantic import BaseModel, Field

JUDGE_MODEL = "claude-opus-5-5"


class Match(BaseModel):
    gold: int = Field(description="Index of the reference item")
    predicted: int = Field(description="Index of the predicted item")


class Matches(BaseModel):
    matches: list[Match]


class SummaryScores(BaseModel):
    coverage: int = Field(description="1-5: how much of the reference's content is covered")
    accuracy: int = Field(description="1-5: absence of claims that contradict the reference")
    conciseness: int = Field(description="1-5: free of filler and repetition")
    rationale: str = Field(description="One or two sentences")


MATCH_SYSTEM = """\
You grade meeting-analysis systems. You are given reference items written by a human annotator
and items predicted by a system, both describing the same meeting. Pair each predicted item with
the reference item that describes the same commitment or decision, even if worded differently
or with a different level of detail. Owners and deadlines may be missing on either side; match on
the substance of the task or decision. Each reference item and each predicted item can be used
at most once. Leave items unmatched when nothing corresponds."""

SUMMARY_SYSTEM = """\
You grade meeting summaries against a human-written reference summary of the same meeting.
Score each dimension from 1 (poor) to 5 (excellent). The candidate may use different words or
add correct detail the reference lacks; judge substance, not wording."""


def _numbered(items: list[str]) -> str:
    return "\n".join(f"{i}. {t}" for i, t in enumerate(items)) or "(none)"


class ClaudeJudge:
    def __init__(self, model: str = JUDGE_MODEL, effort: str = "high") -> None:
        import anthropic

        self.client = anthropic.Anthropic()
        self.model = model
        self.effort = effort

    def _parse(self, system: str, prompt: str, schema):
        response = self.client.beta.messages.parse(
            model=self.model,
            max_tokens=8000,
            system=system,
            messages=[{"role": "user", "content": prompt}],
            output_format=schema,
            output_config={"effort": self.effort},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        if response.stop_reason == "refusal" or response.parsed_output is None:
            raise RuntimeError(f"judge returned no result (stop_reason={response.stop_reason})")
        return response.parsed_output

    def match(self, kind: str, gold: list[str], predicted: list[str]) -> list[tuple[int, int]]:
        if not gold or not predicted:
            return []
        prompt = (
            f"Kind of item: {kind}\n\n<reference>\n{_numbered(gold)}\n</reference>\n\n"
            f"<predicted>\n{_numbered(predicted)}\n</predicted>"
        )
        out = self._parse(MATCH_SYSTEM, prompt, Matches)
        return [(m.gold, m.predicted) for m in out.matches]

    def score_summary(self, reference: str, candidate: str) -> dict:
        prompt = f"<reference>\n{reference}\n</reference>\n\n<candidate>\n{candidate}\n</candidate>"
        return json.loads(self._parse(SUMMARY_SYSTEM, prompt, SummaryScores).model_dump_json())
