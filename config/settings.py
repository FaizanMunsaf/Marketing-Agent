import os
from dotenv import load_dotenv

from ds.llm.ollama import OllamaLLM
load_dotenv()


# configuration
api_key = os.getenv("RESEND_API_KEY")
db_url = os.getenv("DATABASE_URL")
SERP_API_KEY = os.getenv("SERP_API_KEY")
SERP_API_ENDPOINT = os.getenv("SERP_API_ENDPOINT", "https://serpapi.com/search")
SERP_ENGINE = os.getenv("SERP_ENGINE", "google")


current_llm = os.getenv("CURRENT_LLM")
if current_llm is None or current_llm == "":
    current_llm = "ollama"  # Set default to ollama since others aren't implemented

qwen_llm_client = None  # Initialize to None

if current_llm == "openai":
    # Initialize LLM
    pass  # will implement later
    # llm_client = OpenAILLM(...)

elif current_llm == "claude":
    pass  # will implement later
    # llm_client = ClaudeLLM(...)

elif current_llm == "llama":
    pass  # will implement later
    # llm_client = LlamaLLM(...)

elif current_llm == "gemini":
    pass  # will implement later
    # llm_client = GeminiLLM(...)

elif current_llm == "ollama":
    qwen_llm_client = OllamaLLM(
        model_name=os.getenv("OLLAMA_MODEL_NAME", "qwen3:4b"),
        temperature=float(os.getenv("OLLAMA_TEMPERATURE", 0.8)),
    ).model
    llama_llm_client = OllamaLLM(
        model_name=os.getenv("OLLAMA_MODEL_NAME", "llama3.2:latest"),
        temperature=float(os.getenv("OLLAMA_TEMPERATURE", 0.8)),
    ).model


# Fallback to Ollama if llm_client is still None
if qwen_llm_client is None:
    print(f"Warning: LLM '{current_llm}' not implemented. Falling back to Ollama.")
    qwen_llm_client = OllamaLLM(
        model_name=os.getenv("OLLAMA_MODEL_NAME", "qwen3:4b"),
        temperature=float(os.getenv("OLLAMA_TEMPERATURE", 0.8)),
    ).model

# Fallback to Ollama if llm_client is still None
if llama_llm_client is None:
    print(f"Warning: LLM '{current_llm}' not implemented. Falling back to Ollama.")
    llama_llm_client = OllamaLLM(
        model_name=os.getenv("OLLAMA_MODEL_NAME", "llama3.2:latest"),
        temperature=float(os.getenv("OLLAMA_TEMPERATURE", 0.8)),
    ).model
