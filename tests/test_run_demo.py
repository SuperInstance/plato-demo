"""Tests for the single-provider 5-atom reasoning chain (``run_demo.py``)."""
import json

import pytest

import run_demo

ATOM_NAMES = ["PERCEIVE", "ANALYZE", "REASON", "REFINE", "SUBMIT"]


def test_provider_registry_only_declares_deepseek():
    assert set(run_demo.PROVIDERS) == {"deepseek"}


def test_prompt_list_declares_the_five_atoms_in_order():
    assert [name for name, _ in run_demo.PROMPTS] == ATOM_NAMES
    assert all(system_prompt for _, system_prompt in run_demo.PROMPTS)


# --- build_client ----------------------------------------------------------


def test_build_client_reads_the_api_key_from_the_environment(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "secret-key")
    client = run_demo.build_client()
    assert client["api_key"] == "secret-key"
    assert client["model"] == "deepseek-chat"


def test_build_client_exits_when_the_api_key_is_missing(monkeypatch, capsys):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    with pytest.raises(SystemExit) as excinfo:
        run_demo.build_client()
    assert excinfo.value.code == 1
    assert "DEEPSEEK_API_KEY not set" in capsys.readouterr().out


def test_build_client_rejects_an_unknown_provider():
    with pytest.raises(KeyError):
        run_demo.build_client("nope")


# --- build_user_message ----------------------------------------------------


def test_build_user_message_for_the_first_atom_has_no_context():
    message = run_demo.build_user_message("q", "ignored", 1)
    assert message == 'Question: "q"\nWhat helps answer this?'


def test_build_user_message_for_later_atoms_carries_the_context():
    message = run_demo.build_user_message("q", "prior output", 3)
    assert "prior output" in message
    assert 'Question: "q"' in message


# --- chat ------------------------------------------------------------------


def test_chat_posts_json_to_the_deepseek_endpoint(transport):
    client = {"base_url": "https://api.deepseek.com/v1", "model": "deepseek-chat", "api_key": "k"}
    content, usage = run_demo.chat(client, "system text", "user text", opener=transport)

    request = transport.requests[0]
    assert request.full_url == "https://api.deepseek.com/v1/chat/completions"
    assert request.get_method() == "POST"
    assert request.headers["Content-type"] == "application/json"
    assert request.headers["Authorization"] == "Bearer k"

    payload = json.loads(request.data.decode())
    assert payload["model"] == "deepseek-chat"
    assert payload["messages"] == [
        {"role": "system", "content": "system text"},
        {"role": "user", "content": "user text"},
    ]
    assert payload["max_tokens"] == 1500
    assert content == "reply-1"
    assert usage == {"total_tokens": 10}


def test_chat_returns_empty_usage_when_the_provider_omits_it(make_transport):
    transport = make_transport(include_usage=False)
    client = {"base_url": "https://api.deepseek.com/v1", "model": "m", "api_key": "k"}
    content, usage = run_demo.chat(client, "s", "u", opener=transport)
    assert content == "reply-1"
    assert usage == {}


# --- run -------------------------------------------------------------------


def test_run_exits_when_the_api_key_is_missing(monkeypatch, tmp_path, make_transport):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    with pytest.raises(SystemExit) as excinfo:
        run_demo.run("q", output_file=str(tmp_path / "out.txt"), opener=make_transport())
    assert excinfo.value.code == 1


def test_run_returns_five_atoms_in_order(monkeypatch, tmp_path, transport):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
    atoms = run_demo.run("How many crew?", output_file=str(tmp_path / "out.txt"), opener=transport)
    assert [atom["atom"] for atom in atoms] == [1, 2, 3, 4, 5]
    assert [atom["name"] for atom in atoms] == ATOM_NAMES
    assert len(transport.requests) == 5


def test_run_records_the_token_usage_of_every_atom(monkeypatch, tmp_path, make_transport):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
    transport = make_transport(usage={"total_tokens": 4})
    atoms = run_demo.run("q", output_file=str(tmp_path / "out.txt"), opener=transport)
    assert [atom["tokens"] for atom in atoms] == [4] * 5


def test_run_threads_previous_answers_into_later_prompts(monkeypatch, tmp_path, make_transport):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
    transport = make_transport(replies=["alpha", "beta"])
    run_demo.run("q", output_file=str(tmp_path / "out.txt"), opener=transport)

    messages = transport.user_messages()
    assert "alpha" not in messages[0]
    assert "alpha" in messages[1]
    assert "beta" in messages[2]


def test_run_writes_the_transcript_to_the_output_file(monkeypatch, tmp_path, transport):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
    output_file = tmp_path / "out.txt"
    run_demo.run("q", output_file=str(output_file), opener=transport)

    text = output_file.read_text()
    for index, name in enumerate(ATOM_NAMES, 1):
        assert f"ATOM {index}: {name}" in text
    assert "reply-1" in text


def test_run_creates_the_output_directory_when_missing(monkeypatch, tmp_path, transport):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
    output_file = tmp_path / "nested" / "out.txt"
    run_demo.run("q", output_file=str(output_file), opener=transport)
    assert output_file.exists()


# --- main ------------------------------------------------------------------


def test_main_writes_the_transcript_and_returns_zero(monkeypatch, tmp_path, transport):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
    output_file = tmp_path / "out.txt"
    assert run_demo.main(["How many crew?", "deepseek", str(output_file)], opener=transport) == 0
    assert "ATOM 1: PERCEIVE" in output_file.read_text()


def test_main_exits_when_the_api_key_is_missing(monkeypatch, tmp_path, make_transport):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    with pytest.raises(SystemExit) as excinfo:
        run_demo.main(["q", "deepseek", str(tmp_path / "out.txt")], opener=make_transport())
    assert excinfo.value.code == 1