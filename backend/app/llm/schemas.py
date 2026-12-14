"""Structured output Claude returns for a meeting. Also the stored insights format."""

from typing import Literal

from pydantic import BaseModel, Field

SentimentLabel = Literal["positive", "neutral", "negative", "mixed"]


class Topic(BaseModel):
    title: str = Field(description="Short topic name, 2 to 6 words")
    summary: str = Field(description="One or two sentences on what was said about it")
    start_segment: int = Field(description="Index of the segment where the topic starts")


class Decision(BaseModel):
    text: str = Field(description="The decision as one self-contained sentence")
    decided_by: list[str] = Field(description="Speaker labels who made or confirmed it")
    segment: int = Field(description="Index of the segment that best supports it")


class ActionItem(BaseModel):
    task: str = Field(description="What must be done, starting with a verb")
    owner_speaker: str | None = Field(
        description="Speaker label (e.g. SPEAKER_01) of the person responsible, or null"
    )
    owner_name: str | None = Field(
        description="Owner's name if said in the meeting (may be someone absent), else null"
    )
    deadline_text: str | None = Field(
        description="Deadline exactly as phrased in the meeting, e.g. 'by next Friday', or null"
    )
    deadline_date: str | None = Field(
        description="Deadline resolved to YYYY-MM-DD using the meeting date, or null if none"
    )
    priority: Literal["high", "medium", "low"]
    segment: int = Field(description="Index of the segment where it was assigned or agreed")


class SpeakerSentiment(BaseModel):
    speaker: str = Field(description="Speaker label")
    sentiment: SentimentLabel
    score: float = Field(description="-1.0 (very negative) to 1.0 (very positive)")
    note: str = Field(description="One short phrase on their tone")


class SpeakerNameGuess(BaseModel):
    speaker: str = Field(description="Speaker label")
    name: str = Field(description="Most likely real name or role")
    evidence: str = Field(description="Short quote or reason, e.g. 'addressed as Anna in seg 12'")


class MeetingInsights(BaseModel):
    title: str = Field(description="A descriptive meeting title, at most 10 words")
    summary: str = Field(description="Abstractive summary, 3 to 6 sentences, past tense")
    key_points: list[str] = Field(description="3 to 8 most important points")
    topics: list[Topic]
    decisions: list[Decision]
    action_items: list[ActionItem]
    open_questions: list[str] = Field(description="Issues raised but not resolved")
    overall_sentiment: SentimentLabel
    overall_sentiment_score: float = Field(description="-1.0 to 1.0")
    speaker_sentiment: list[SpeakerSentiment]
    speaker_names: list[SpeakerNameGuess] = Field(
        description="Only speakers whose name or role is clearly indicated"
    )
