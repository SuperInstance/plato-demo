#!/usr/bin/env python3
"""PLATO Demo - runs 5-atom reasoning chain via DeepSeek."""
import json
import os
import sys
import urllib.request

PROVIDERS = {
    "deepseek": {"base_url": "https://api.deepseek.com/v1", "env_key": "DEEPSEEK_API_KEY", "model": "deepseek-chat"},
}

DEFAULT_QUESTION = "What is the optimal team size for a fishing crew?"
DEFAULT_OUTPUT_PATH = "/tmp/plato-demo/output.txt"

PROMPTS = [
    ("PERCEIVE", "You are a perceptive analyst. Identify what's known and gaps. Be concise."),
    ("ANALYZE", "Break the question into constraints, variables, stakeholders, tradeoffs. Be specific."),
    ("REASON", "Derive a specific, actionable answer. Give numbers and conditions."),
    ("REFINE", "Critically review. Find edge cases, assumptions, oversimplifications."),
    ("SUBMIT", "Synthesize into a final answer. Specific, practical, condition-aware."),
]


def chat(client, system, message, temp=0.7, opener=None):
    """Send one chat completion request.

    Returns a ``(content, usage)`` tuple. ``opener`` is the callable used to
    perform the HTTP request; it defaults to ``urllib.request.urlopen`` and
    exists so callers (and tests) can supply their own transport.
    """
    opener = opener or urllib.request.urlopen
    payload = {
        "model": client["model"],
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": message}],
        "temperature": temp,
        "max_tokens": 1500
    }
    req = urllib.request.Request(
        f"{client['base_url']}/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {client['api_key']}"},
        method="POST"
    )
    resp = opener(req, timeout=120)
    data = json.loads(resp.read())
    return data["choices"][0]["message"]["content"], data.get("usage", {})


def build_client(provider="deepseek"):
    """Build the client dict for ``provider``.

    Exits with status 1 when the provider's API key is not configured.
    """
    client_cfg = PROVIDERS[provider]
    api_key = os.environ.get(client_cfg["env_key"], "")
    if not api_key:
        print(f"ERROR: {client_cfg['env_key']} not set")
        sys.exit(1)
    return {"base_url": client_cfg["base_url"], "model": client_cfg["model"], "api_key": api_key}


def build_user_message(question, context, index):
    """Build the user message for atom ``index`` (1-based).

    Atoms after the first receive the accumulated context of the atoms that
    already ran.
    """
    if index == 1:
        return f"Question: \"{question}\"\nWhat helps answer this?"
    return f"Question: \"{question}\"\n\nPrevious:\n{context}\n\nYour analysis:"


def write_output(atoms, output_file):
    """Write the chain to ``output_file`` as a human readable transcript."""
    directory = os.path.dirname(output_file)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(output_file, "w") as f:
        for atom in atoms:
            f.write(f"\n{'='*60}\n")
            f.write(f"  ATOM {atom['atom']}: {atom['name']}\n")
            f.write(f"{'='*60}\n")
            f.write(atom["response"] + "\n")
    return output_file


def run(question, provider="deepseek", opener=None, output_file=DEFAULT_OUTPUT_PATH):
    """Run the 5-atom chain, writing the transcript to ``output_file``."""
    client = build_client(provider)

    print(f"\n{'='*60}")
    print(f"  PLATO 5-ATOM REASONING CHAIN")
    print(f"{'='*60}")
    print(f"  Question: {question}")
    print(f"  Provider: {provider} ({client['model']})")
    print(f"{'='*60}\n")

    atoms = []
    context = ""
    for i, (name, sys_prompt) in enumerate(PROMPTS, 1):
        msg = build_user_message(question, context, i)
        resp, usage = chat(client, sys_prompt, msg, opener=opener)
        atoms.append({"atom": i, "name": name, "response": resp, "tokens": usage.get("total_tokens", 0)})
        context += f"\n[{name}] {resp}"
        print(f"ATOM {i}: {name}")
        print(resp[:300])
        print()

    print(f"{'='*60}")
    print(f"  LLM calls: 5/5 (real inference, not templates)")
    print(f"  Total tokens: {sum(a['tokens'] for a in atoms):,}")
    print(f"{'='*60}\n")

    write_output(atoms, output_file)
    print(f"Output saved to {output_file}")
    return atoms


def main(argv=None, opener=None):
    """CLI entry point. Returns the process exit code."""
    argv = list(sys.argv[1:] if argv is None else argv)
    q = argv[0] if len(argv) > 0 else DEFAULT_QUESTION
    p = argv[1] if len(argv) > 1 else "deepseek"
    output_file = argv[2] if len(argv) > 2 else DEFAULT_OUTPUT_PATH
    run(q, p, opener=opener, output_file=output_file)
    return 0


if __name__ == "__main__":
    sys.exit(main())