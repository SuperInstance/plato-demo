"""Tests for the multi-provider 5-atom reasoning runner (``demo.py``)."""
import json

import pytest

import demo

ATOM_NAMES = ["PERCEIVE", "ANALYZE", "REASON", "REFINE", "SUBMIT"]


def sample_result():
    chain = [
        {"atom": i + 1, "name": name, "response": f"response-{i}", "llm_call": True, "tokens": {"total_tokens": 10}}
        for i, name in enumerate(ATOM_NAMES)
    ]
    return {"question": "q", "answer": "response-4", "chain": chain, "total_tokens": 50}


# --- provider registry ----------------------------------------------------


def test_provider_registry_covers_the_three_supported_providers():
    assert set(demo.PROVIDERS) == {"deepseek", "groq", "siliconflow"}


@pytest.mark.parametrize("provider", ["deepseek", "groq", "siliconflow"])
def test_provider_config_declares_base_url_env_key_and_model(provider):
    config = demo.PROVIDERS[provider]
    assert config["base_url"].startswith("https://")
    assert config["env_key"].endswith("_API_KEY")
    assert config["model"]


def test_build_client_reads_the_api_key_from_the_environment(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "secret-key")
    client = demo.build_client("groq")
    assert client == {
        "base_url": demo.PROVIDERS["groq"]["base_url"],
        "model": demo.PROVIDERS["groq"]["model"],
        "api_key": "secret-key",
    }


def test_build_client_exits_when_the_api_key_is_missing(monkeypatch, capsys):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    with pytest.raises(SystemExit) as excinfo:
        demo.build_client("deepseek")
    assert excinfo.value.code == 1
    assert "DEEPSEEK_API_KEY not set" in capsys.readouterr().out


def test_build_client_rejects_an_unknown_provider():
    with pytest.raises(KeyError):
        demo.build_client("does-not-exist")


# --- chat ------------------------------------------------------------------


def test_chat_posts_json_to_the_chat_completions_endpoint(transport):
    client = {"base_url": "https://example.test/v1", "model": "some-model", "api_key": "k"}
    content, usage = demo.chat(client, "system text", "user text", opener=transport)

    request = transport.requests[0]
    assert request.full_url == "https://example.test/v1/chat/completions"
    assert request.get_method() == "POST"
    assert request.headers["Content-type"] == "application/json"
    assert request.headers["User-agent"] == "plato-demo/1.0"
    assert request.headers["Authorization"] == "Bearer k"

    payload = json.loads(request.data.decode())
    assert payload["model"] == "some-model"
    assert payload["messages"] == [
        {"role": "system", "content": "system text"},
        {"role": "user", "content": "user text"},
    ]
    assert payload["temperature"] == 0.7
    assert payload["max_tokens"] == 1500
    assert content == "reply-1"
    assert usage == {"total_tokens": 10}


def test_chat_honours_a_custom_temperature(transport):
    client = {"base_url": "https://example.test/v1", "model": "m", "api_key": "k"}
    demo.chat(client, "s", "u", temp=0.1, opener=transport)
    assert transport.payloads()[0]["temperature"] == 0.1


def test_chat_returns_empty_usage_when_the_provider_omits_it(make_transport):
    transport = make_transport(include_usage=False)
    client = {"base_url": "https://example.test/v1", "model": "m", "api_key": "k"}
    content, usage = demo.chat(client, "s", "u", opener=transport)
    assert content == "reply-1"
    assert usage == {}


def test_chat_raises_key_error_on_a_malformed_response(make_transport):
    transport = make_transport(raw_payload={"unexpected": True})
    client = {"base_url": "https://example.test/v1", "model": "m", "api_key": "k"}
    with pytest.raises(KeyError):
        demo.chat(client, "s", "u", opener=transport)


# --- run -------------------------------------------------------------------


def test_run_exits_when_the_api_key_is_missing(monkeypatch, make_transport):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    with pytest.raises(SystemExit) as excinfo:
        demo.run("q", "deepseek", opener=make_transport())
    assert excinfo.value.code == 1


def test_run_rejects_an_unknown_provider(monkeypatch, make_transport):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
    with pytest.raises(KeyError):
        demo.run("q", "nope", opener=make_transport())


def test_run_returns_five_atoms_in_order(monkeypatch, transport):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
    result = demo.run("How many crew?", "deepseek", opener=transport)

    assert result["question"] == "How many crew?"
    assert [atom["atom"] for atom in result["chain"]] == [1, 2, 3, 4, 5]
    assert [atom["name"] for atom in result["chain"]] == ATOM_NAMES
    assert len(transport.requests) == 5


def test_run_answers_with_the_last_atom(monkeypatch, transport):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
    result = demo.run("q", "deepseek", opener=transport)
    assert result["answer"] == result["chain"][-1]["response"]


def test_run_marks_every_atom_as_a_real_llm_call(monkeypatch, transport):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
    result = demo.run("q", "deepseek", opener=transport)
    assert all(atom["llm_call"] is True for atom in result["chain"])


def test_run_totals_the_token_usage_of_every_atom(monkeypatch, make_transport):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
    transport = make_transport(usage={"total_tokens": 7})
    result = demo.run("q", "deepseek", opener=transport)

    assert result["total_tokens"] == 35
    assert all(atom["tokens"] == {"total_tokens": 7} for atom in result["chain"])


def test_run_totals_zero_when_the_provider_reports_no_usage(monkeypatch, make_transport):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
    transport = make_transport(include_usage=False)
    result = demo.run("q", "deepseek", opener=transport)
    assert result["total_tokens"] == 0


def test_run_sends_the_question_to_every_atom(monkeypatch, transport):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
    demo.run("How many crew?", "deepseek", opener=transport)
    assert all("How many crew?" in message for message in transport.user_messages())


def test_run_uses_a_distinct_system_prompt_per_atom(monkeypatch, transport):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
    demo.run("q", "deepseek", opener=transport)
    system_messages = transport.system_messages()
    assert len(system_messages) == 5
    assert len(set(system_messages)) == 5


def test_run_threads_previous_answers_into_later_prompts(monkeypatch, make_transport):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
    transport = make_transport(replies=["alpha", "beta"])
    demo.run("q", "deepseek", opener=transport)

    messages = transport.user_messages()
    assert "alpha" not in messages[0]
    assert "alpha" in messages[1]
    assert "alpha" in messages[2]
    assert "beta" in messages[2]


def test_run_uses_the_endpoint_and_model_of_the_selected_provider(monkeypatch, transport):
    monkeypatch.setenv("SILICONFLOW_API_KEY", "k")
    demo.run("q", "siliconflow", opener=transport)
    assert transport.requests[0].full_url == "https://api.siliconflow.com/v1/chat/completions"
    assert transport.payloads()[0]["model"] == "deepseek-ai/DeepSeek-V3"


# --- write_output ----------------------------------------------------------


def test_write_output_lists_every_atom_and_the_final_answer(tmp_path):
    output_file = tmp_path / "out.txt"
    demo.write_output(sample_result(), str(output_file))
    text = output_file.read_text()
    for name in ATOM_NAMES:
        assert f"ATOM {ATOM_NAMES.index(name) + 1}: {name}" in text
    assert "FINAL ANSWER: response-4" in text
    assert "Total tokens: 50" in text


def test_write_output_creates_missing_directories(tmp_path):
    output_file = tmp_path / "nested" / "dir" / "out.txt"
    demo.write_output(sample_result(), str(output_file))
    assert output_file.exists()


def test_write_output_overwrites_a_previous_transcript(tmp_path):
    output_file = tmp_path / "out.txt"
    output_file.write_text("stale content")
    demo.write_output(sample_result(), str(output_file))
    assert "stale content" not in output_file.read_text()


# --- main ------------------------------------------------------------------


def test_main_writes_the_transcript_to_the_requested_path(monkeypatch, tmp_path, transport):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
    output_file = tmp_path / "out.txt"
    assert demo.main(["How many crew?", "deepseek", str(output_file)], opener=transport) == 0
    text = output_file.read_text()
    assert "ATOM 1: PERCEIVE" in text
    assert "FINAL ANSWER:" in text


def test_main_selects_the_provider_from_argv(monkeypatch, tmp_path, transport):
    monkeypatch.setenv("GROQ_API_KEY", "k")
    output_file = tmp_path / "out.txt"
    demo.main(["q", "groq", str(output_file)], opener=transport)
    assert transport.requests[0].full_url == "https://api.groq.com/openai/v1/chat/completions"


def test_main_defaults_to_the_deepseek_provider(monkeypatch, tmp_path, transport):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    output_file = tmp_path / "out.txt"
    demo.main(["q", "deepseek", str(output_file)], opener=transport)
    assert transport.requests[0].full_url == "https://api.deepseek.com/v1/chat/completions"


def test_main_exits_when_the_api_key_is_missing(monkeypatch, tmp_path, make_transport):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    with pytest.raises(SystemExit) as excinfo:
        demo.main(["q", "deepseek", str(tmp_path / "out.txt")], opener=make_transport())
    assert excinfo.value.code == 1