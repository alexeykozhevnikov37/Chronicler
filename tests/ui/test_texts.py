import pytest

from chronicler.calendar import Span
from chronicler.ui.texts import header_text, span_words, waiting_text


@pytest.mark.parametrize("span,words", [(Span(23), "23 years"), (Span(0, 6), "6 months"), (Span(1), "1 year"),
                                        (Span(29, 2, 3), "29 years, 2 months and 3 days"), (Span(0, 1, 1), "1 month and 1 day")])
def test_span_words(span, words):
    assert span_words(span) == words


def test_waiting_and_header():
    assert waiting_text({"kind": "agent", "role": "conflict"}, "normal") == "The Chronicler thinks about war..."
    assert waiting_text({"kind": "agent", "role": "continuity"}, "normal") == \
        "The Chronicler thinks about the future and the past..."
    assert waiting_text({"kind": "chronicler", "call": "intake"}, "normal") == "The Chronicler thinks about philosophy..."
    assert waiting_text(None, "normal") == "The Chronicler thinks about philosophy..."
    assert waiting_text({"kind": "agent", "role": "economy"}, "fate") == "The Chronicler thinks about Fate"
    assert header_text(None) == "Choosing time span duration"
    assert header_text(Span(23)) == "Generating the chronicle for next 23 years"


def test_explore_waiting_text():
    from chronicler.ui.texts import EXPLORE_WAITING
    assert EXPLORE_WAITING == "The Chronicler ponders over your question..."
    assert waiting_text({"kind": "chronicler", "call": "explore_route"}, "normal", "explore") == EXPLORE_WAITING
    assert waiting_text(None, "normal", "explore") == EXPLORE_WAITING
    assert waiting_text({"kind": "agent", "role": "culture"}, "normal", "explore") ==         "The Chronicler thinks about culture..."
    assert waiting_text(None, "normal", "observe") == "The Chronicler thinks about philosophy..."
    assert waiting_text({"kind": "agent", "role": "economy"}, "fate", "explore") == "The Chronicler thinks about Fate"
