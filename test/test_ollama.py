import sys
from pathlib import Path

# Repo root on sys.path so `python test\test_ollama.py` works from project root
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config.settings import qwen_llm_client
from config.settings import llama_llm_client
print(qwen_llm_client.invoke("Say hello").content)
print(llama_llm_client.invoke("Say hello").content)
