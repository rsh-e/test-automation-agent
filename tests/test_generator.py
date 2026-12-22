from types import SimpleNamespace

import pytest

from issue_test_agent.generator import ClaudeGenerator, GenerationError, ReplayGenerator
from issue_test_agent.models import GeneratedSpec


class FakeBlock:
    def __init__(self, data):
        self._data = data

    def model_dump(self, exclude_none=False):
        return dict(self._data)


def _response(spec, stop_reason="end_turn"):
    return SimpleNamespace(
        stop_reason=stop_reason,
        parsed_output=spec,
        model="claude-opus-5-5",
        content=[FakeBlock({"type": "text", "text": "{...}", "parsed_output": "drop me"})],
        usage=SimpleNamespace(input_tokens=10, output_tokens=20, cache_read_input_tokens=0),
    )


class FakeClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(parse=self._parse))

    def _parse(self, **kwargs):
        self.calls.append(kwargs)
        return self.responses.pop(0)


def test_good_spec_needs_one_call_with_expected_request_shape(spec, ctx, seed_issues):
    client = FakeClient([_response(spec)])
    result = ClaudeGenerator(client=client).generate(seed_issues[1], ctx)

    assert result.warnings == [] and result.generator == "claude-opus-5-5"
    call = client.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert call["output_format"] is GeneratedSpec
    assert call["thinking"] == {"type": "adaptive"}
    assert call["fallbacks"] == "default"
    assert call["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert '<issue number="2">' in call["messages"][0]["content"]


def test_failing_gates_trigger_one_revision_round(raw_spec, spec, ctx, seed_issues):
    raw_spec["service"] = "not-a-service"
    bad = GeneratedSpec.model_validate(raw_spec)
    client = FakeClient([_response(bad), _response(spec)])
    result = ClaudeGenerator(client=client).generate(seed_issues[1], ctx)

    assert len(client.calls) == 2 and result.warnings == []
    messages = client.calls[1]["messages"]
    assert [m["role"] for m in messages] == ["user", "assistant", "user"]
    assert "parsed_output" not in messages[1]["content"][0]
    assert "not-a-service" in messages[2]["content"]


def test_warnings_kept_if_revision_still_fails(raw_spec, ctx, seed_issues):
    raw_spec["service"] = "not-a-service"
    bad = GeneratedSpec.model_validate(raw_spec)
    result = ClaudeGenerator(client=FakeClient([_response(bad), _response(bad)])).generate(seed_issues[1], ctx)
    assert any("not in the service catalog" in w for w in result.warnings)


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens"])
def test_unusable_stop_reasons_raise(spec, ctx, seed_issues, stop_reason):
    client = FakeClient([_response(spec, stop_reason=stop_reason)])
    with pytest.raises(GenerationError):
        ClaudeGenerator(client=client).generate(seed_issues[1], ctx)


def test_replay_generator_missing_file_raises(tmp_path, ctx, seed_issues):
    with pytest.raises(GenerationError):
        ReplayGenerator(tmp_path).generate(seed_issues[0], ctx)
