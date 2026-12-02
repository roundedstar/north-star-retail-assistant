"""Local embedding adapter. The embedding provider can be swapped independently."""

from __future__ import annotations

from collections.abc import Iterable


DEFAULT_MODEL = "BAAI/bge-small-en-v1.5"


class FastEmbedder:
    def __init__(self, model_name: str = DEFAULT_MODEL) -> None:
        from fastembed import TextEmbedding

        self.model_name = model_name
        self._model = TextEmbedding(model_name=model_name)

    def embed(self, texts: Iterable[str]) -> list[list[float]]:
        return [vector.tolist() for vector in self._model.embed(list(texts))]
