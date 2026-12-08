from langchain_ollama import ChatOllama

from ds.llm.base import LLMModel


class OllamaLLM(LLMModel):
    def __init__(
        self,
        model_name: str = "qwen3:4b",
        temperature: float = 0.8,
        base_url: str | None = None,
    ):
        self.model = ChatOllama(
            model=model_name,
            temperature=temperature,
            base_url=base_url,
        )

    def invoke(self, messages):
        return self.model.invoke(messages).content
