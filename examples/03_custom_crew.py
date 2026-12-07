"""Build a custom crew with your own agent and tool.

Run with ``--dry-run`` style safety: it only assembles the crew, it does not call the model.

    python examples/03_custom_crew.py
"""

from __future__ import annotations

from crewai import Agent, Crew, Process, Task
from crewai.tools import BaseTool
from pydantic import BaseModel, Field

from llmteam.config import get_settings
from llmteam.llm import build_llm


class WordCountInput(BaseModel):
    text: str = Field(..., description="Text to measure.")


class WordCountTool(BaseTool):
    """A minimal custom tool: deterministic, typed, no network."""

    name: str = "word_count"
    description: str = "Count words and characters in a block of text."
    args_schema: type[BaseModel] = WordCountInput

    def _run(self, text: str) -> str:
        words = len(text.split())
        return f"words={words} characters={len(text)}"


def main() -> None:
    settings = get_settings()
    llm = build_llm(settings)

    editor = Agent(
        role="Copy Editor",
        goal="Tighten a paragraph without losing meaning.",
        backstory=(
            "You edit technical prose for a living. You cut adverbs, split long sentences and "
            "never change a number."
        ),
        tools=[WordCountTool()],
        llm=llm,
        verbose=False,
        allow_delegation=False,
        max_iter=5,
    )

    task = Task(
        description=(
            "Rewrite this paragraph to at most 60 words, then report its word count:\n\n"
            "'In order to be able to effectively ensure that all of the stakeholders are properly "
            "informed about the various different changes that are being made to the platform, we "
            "will be sending out a series of communications.'"
        ),
        expected_output="The rewritten paragraph followed by the tool's word count.",
        agent=editor,
    )

    crew = Crew(agents=[editor], tasks=[task], process=Process.sequential, verbose=False, memory=False)
    print(f"crew ready: {len(crew.agents)} agent(s), {len(crew.tasks)} task(s)")
    print("call crew.kickoff() to execute it")


if __name__ == "__main__":
    main()
