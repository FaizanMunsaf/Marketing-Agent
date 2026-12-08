"""Manual smoke check: is Ollama reachable with the configured models?

Run from the repo root:  python scripts/check_ollama.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ds.llm.factory import get_llm  # noqa: E402

print(get_llm().invoke("Say hello").content)
print(get_llm("email").invoke("Say hello").content)
