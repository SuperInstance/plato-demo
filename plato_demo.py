#!/usr/bin/env python3
"""PLATO 5-atom reasoning chain — single-provider (DeepSeek) entry point."""
import json
import os
import sys
import urllib.request

API_URL = "https://api.deepseek.com/v1/chat/completions"
MODEL = "deepseek-chat"
API_KEY_ENV = "DEEPSEEK_API_KEY"
DEFAULT_QUESTION = "What is the optimal team size for a fishing crew?"
DEFAULT_OUTPUT_PATH = "/tmp/plato-demo/output.txt"

PROMPTS = [
    ("PERCEIVE", "You are a perceptive analyst. Identify what's known about this topic. Be concise."),
    ("ANALYZE", "Break into constraints, variables, stakeholders, tradeoffs."),
    ("REASON", "Derive a specific answer with conditions and numbers."),
    ("REFINE", "Critically review. Find edge cases and assumptions."),
    ("SUBMIT", "Give a final synthesized answer."),
]


def build_user_message(question, context, index):
    """Build the user message for atom ``index`` (1-based).

    Atoms after the first receive the accumulated context of the atoms that
    already ran.
    """
    if index > 1:
        return f"Q: {question}\n\nPrevious:\n{context}\n\nYour step:"
    return f"Q: {question}\n\nWhat helps?"


def chat(system, message, api_key, opener=None, url=API_URL):
    """Send one chat completion request and return the assistant content.

    ``opener`` is the callable used to perform the HTTP request; it defaults
    to ``urllib.request.urlopen`` and exists so callers (and tests) can
    supply their own transport.
    """
    opener = opener or urllib.request.urlopen
    payload = {"model": MODEL, "messages": [{"role": "system", "content": system}, {"role": "user", "content": message}], "temperature": 0.7, "max_tokens": 1200}
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers, method="POST")
    with opener(req, timeout=120) as resp:
        body = json.loads(resp.read())
    return body["choices"][0]["message"]["content"]


def write_output(atoms, output_file=DEFAULT_OUTPUT_PATH):
    """Append the chain to ``output_file`` as a human readable transcript."""
    directory = os.path.dirname(output_file)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(output_file, "a") as f:
        for atom in atoms:
            f.write(f"\n{'='*60}\n")
            f.write(f"ATOM {atom['atom']}: {atom['name']}\n")
            f.write(f"{'='*60}\n")
            f.write(atom["response"] + "\n")
    return output_file


def run(question, api_key, opener=None, output_file=DEFAULT_OUTPUT_PATH):
    """Run the 5-atom chain and return the list of atom results."""
    if not api_key:
        print(f"ERROR: {API_KEY_ENV} not set")
        sys.exit(1)

    atoms = []
    context = ""
    for i, (name, system_prompt) in enumerate(PROMPTS, 1):
        message = build_user_message(question, context, i)
        response = chat(system_prompt, message, api_key, opener=opener)
        atoms.append({"atom": i, "name": name, "response": response})
        context += f"\n[{name}] {response}"
        print(f"\n── ATOM {i}: {name} ──")
        print(response[:400])

    write_output(atoms, output_file)
    return atoms


def main(argv=None, opener=None):
    """CLI entry point. Returns the process exit code."""
    argv = list(sys.argv[1:] if argv is None else argv)
    question = argv[0] if len(argv) > 0 else DEFAULT_QUESTION
    output_file = argv[1] if len(argv) > 1 else DEFAULT_OUTPUT_PATH
    api_key = os.environ.get(API_KEY_ENV, "")
    if not api_key:
        print(f"ERROR: {API_KEY_ENV} not set")
        return 1

    print(f"\n{'='*60}\n  PLATO 5-ATOM REASONING\n{'='*60}\n  Q: {question}\n{'='*60}\n")
    run(question, api_key, opener=opener, output_file=output_file)
    print(f"\n{'='*60}\n  All 5 atoms via REAL LLM calls ({MODEL})\n{'='*60}\n")
    print(f"Output saved to {output_file}")
    return 0


if __name__ == "__main__":
    sys.exit(main())