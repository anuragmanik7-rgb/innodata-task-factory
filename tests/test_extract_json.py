"""Reading the JSON answer out of a model reply."""

import pytest

from tfactory.llm import extract_json


def test_plain_and_fenced_objects():
    assert extract_json('{"a": 1}') == {"a": 1}
    assert extract_json('Here it is:\n```json\n{"a": [1, 2]}\n```\n') == {"a": [1, 2]}


def test_code_fragments_in_prose_do_not_win():
    # A real reply from the final run's first attempt: the review quoted `list(x or [])` before its JSON verdict.
    reply = "- `list(requires_params or [])` keeps duplicates and order.\n\nNothing here.\n\n{\"verdict\": \"ok\", \"issues\": []}"
    assert extract_json(reply) == {"verdict": "ok", "issues": []}
    quoted = 'to_info_dict() gives {"min": 1}.\n\n{"verdict": "revise", "issues": ["min is not checked"]}'
    assert extract_json(quoted) == {"verdict": "revise", "issues": ["min is not checked"]}


def test_top_level_array_answers():
    assert extract_json('ranking: ["b", "a", "c"] (best first)') == ["b", "a", "c"]
    assert extract_json('[{"id": "a"}, {"id": "b"}]') == [{"id": "a"}, {"id": "b"}]


def test_no_json():
    with pytest.raises(ValueError):
        extract_json("no answer")
