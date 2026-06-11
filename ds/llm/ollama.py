from langchain_ollama import ChatOllama

from ds.llm.base import LLMModel

class OllamaLLM(LLMModel):
    def __init__(self, model_name: str = "qwen3:4b", temperature: float = 0.8):
        self.model = ChatOllama(
            model=model_name,
            temperature=temperature,
            streaming=False
        )
    
    def invoke(self, messages):
        return self.llm.invoke(messages).content
