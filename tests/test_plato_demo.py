"""Tests for the packaged DeepSeek entry point (``plato_demo.py``)."""
import json

import pytest

import plato_demo

ATOM_NAMES = ["PERCEIVE", "ANALYZE", "REASON", "REFINE", "SUBMIT"]


def test_module_exposes_the_deepseek_endpoint_and_model():
    assert plato_demo.API_URL == "https://api.deepseek.com/v1/chat/completions"
    assert plato_demo.MODEL == "deepseek-chat"
    assert plato_demo.API_KEY_ENV == "DEEPSEEK_API_KEY"


def test_prompt_list_declares_the_five_atoms_in_order():
    assert [name for name, _ in plato_demo.PROMPTS] == ATOM_NAMES
    assert all(system_prompt for _, system_prompt in plato_demo.PROMPTS)


# --- build_user_message ----------------------------------------------------


def test_build_user_message_for_the_first_atom_has_no_context():
    message = plato_demo.build_user_message("q", "ignored", 1)
    assert message == "Q: q\n\nWhat helps?"


def test_build_user_message_for_later_atoms_carries_the_context():
    message = plato_demo.build_user_message("q", "prior output", 2)
    assert "prior output" in message
    assert message.endswith("Your step:")


# --- chat ------------------------------------------------------------------


def test_chat_posts_json_with_a_bearer_token(transport):
    content = plato_demo.chat("system text", "user text", "secret-key", opener=transport)

    request = transport.requests[0]
    assert request.full_url == "https://api.deepseek.com/v1/chat/completions"
    assert request.get_method() == "POST"
    assert request.headers["Content-type"] == "application/json"
    assert request.headers["Authorization"] == "Bearer secret-key"

    payload = json.loads(request.data.decode())
    assert payload["model"] == "deepseek-chat"
    assert payload["messages"] == [
        {"role": "system", "content": "system text"},
        {"role": "user", "content": "user text"},
    ]
    assert payload["temperature"] == 0.7
    assert payload["max_tokens"] == 1200
    assert content == "reply-1"


def test_chat_raises_key_error_on_a_malformed_response(make_transport):
    transport = make_transport(raw_payload={"unexpected": True})
    with pytest.raises(KeyError):
        plato_demo.chat("s", "u", "k", opener=transport)


# --- run -------------------------------------------------------------------


def test_run_exits_when_the_api_key_is_empty(capsys):
    with pytest.raises(SystemExit) as excinfo:
        plato_demo.run("q", "")
    assert excinfo.value.code == 1
    assert "DEEPSEEK_API_KEY not set" in capsys.readouterr().out


def test_run_returns_five_atoms_in_order(tmp_path, transport):
    atoms = plato_demo.run("How many crew?", "secret-key", opener=transport, output_file=str(tmp_path / "out.txt"))
    assert [atom["atom"] for atom in atoms] == [1, 2, 3, 4, 5]
    assert [atom["name"] for atom in atoms] == ATOM_NAMES
    assert len(transport.requests) == 5


def test_run_threads_previous_answers_into_later_prompts(tmp_path, make_transport):
    transport = make_transport(replies=["alpha", "beta"])
    plato_demo.run("q", "secret-key", opener=transport, output_file=str(tmp_path / "out.txt"))

    messages = transport.user_messages()
    assert "alpha" not in messages[0]
    assert "alpha" in messages[1]
    assert "beta" in messages[2]


def test_run_sends_the_question_to_every_atom(tmp_path, transport):
    plato_demo.run("How many crew?", "secret-key", opener=transport, output_file=str(tmp_path / "out.txt"))
    assert all("How many crew?" in message for message in transport.user_messages())


def test_run_writes_the_transcript_to_the_output_file(tmp_path, transport):
    output_file = tmp_path / "out.txt"
    plato_demo.run("q", "secret-key", opener=transport, output_file=str(output_file))

    text = output_file.read_text()
    for index, name in enumerate(ATOM_NAMES, 1):
        assert f"ATOM {index}: {name}" in text


def test_run_appends_to_an_existing_transcript(tmp_path, transport):
    output_file = tmp_path / "out.txt"
    output_file.write_text("PREVIOUS RUN\n")
    plato_demo.run("q", "secret-key", opener=transport, output_file=str(output_file))
    assert output_file.read_text().startswith("PREVIOUS RUN\n")


def test_run_creates_the_output_directory_when_missing(tmp_path, transport):
    output_file = tmp_path / "nested" / "out.txt"
    plato_demo.run("q", "secret-key", opener=transport, output_file=str(output_file))
    assert output_file.exists()


# --- main ------------------------------------------------------------------


def test_main_returns_one_when_the_api_key_is_missing(monkeypatch, tmp_path, capsys, make_transport):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    assert plato_demo.main(["q", str(tmp_path / "out.txt")], opener=make_transport()) == 1
    assert "DEEPSEEK_API_KEY not set" in capsys.readouterr().out


def test_main_writes_the_transcript_and_returns_zero(monkeypatch, tmp_path, transport):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "secret-key")
    output_file = tmp_path / "out.txt"
    assert plato_demo.main(["How many crew?", str(output_file)], opener=transport) == 0
    assert "ATOM 1: PERCEIVE" in output_file.read_text()


def test_main_uses_the_default_question_when_no_argument_is_given(monkeypatch, tmp_path, transport):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "secret-key")
    output_file = tmp_path / "out.txt"
    monkeypatch.setattr(plato_demo, "DEFAULT_OUTPUT_PATH", str(output_file))
    plato_demo.main([], opener=transport)
    assert plato_demo.DEFAULT_QUESTION in transport.user_messages()[0]
    assert output_file.exists()