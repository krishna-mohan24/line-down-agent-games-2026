"""Follow-up suggestions stay within what the agent's tools can answer (conductor finding after g01)."""

from types import SimpleNamespace

from app.agents.blast_radius.card import build_card
from app.core.config import Settings
from app.services.suggestions import describe_assistant, suggest_next_prompt


class FakeModels:
    def __init__(self):
        self.contents = None

    async def generate_content(self, *, model, contents, config):
        self.contents = contents
        return SimpleNamespace(
            usage_metadata=None,
            parsed=None,
            text='{"next_prompt": "Does the NorthRiver fire affect the C3 crossover?"}',
        )


async def test_suggestion_prompt_lists_the_tools_and_forbids_other_questions():
    models = FakeModels()
    client = SimpleNamespace(aio=SimpleNamespace(models=models))
    assistant = describe_assistant(build_card(Settings()))
    text, _ = await suggest_next_prompt(
        client,
        "m",
        question="Does the NorthRiver fire affect our pickup?",
        answer="I can't rule it out.",
        assistant=assistant,
    )
    assert text == "Does the NorthRiver fire affect the C3 crossover?"
    assert "graph_trace_exposure" in models.contents
    assert "the only things it can answer" in models.contents
    assert "contact details" in models.contents and "never make up a name" in models.contents
