from abc import ABC, abstractmethod
from langchain_core.documents import Document


class LLMModel(ABC):
    """
    Abstract class for generating answers using an LLM based on query + context.
    """

    @abstractmethod
    def invoke(
        self, message: str
    ) -> str:
        pass

