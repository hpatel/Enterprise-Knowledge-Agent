"""Provider abstractions for LLM, Embedding, and Vector Store.

This module defines protocols (interfaces) for the three core provider types,
along with factory functions to instantiate concrete implementations based on
configuration. This allows swapping providers without changing application code.
"""

from abc import abstractmethod
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from app.core.config import Settings

# =============================================================================
# Data Classes
# =============================================================================


@dataclass(frozen=True)
class ChatMessage:
    """A single message in a chat conversation."""

    role: str  # "system", "user", "assistant"
    content: str


@dataclass(frozen=True)
class ChatResponse:
    """Response from an LLM chat completion."""

    content: str
    model: str
    usage: dict[str, int] | None = None


@dataclass(frozen=True)
class EmbeddingResponse:
    """Response from an embedding provider."""

    embeddings: list[list[float]]
    model: str
    usage: dict[str, int] | None = None


@dataclass(frozen=True)
class VectorSearchResult:
    """A single result from vector search."""

    id: str
    score: float
    metadata: dict[str, Any]
    text: str | None = None


@dataclass(frozen=True)
class VectorSearchResponse:
    """Response from a vector store query."""

    results: list[VectorSearchResult]
    namespace: str


# =============================================================================
# Protocols (Interfaces)
# =============================================================================


@runtime_checkable
class LLMProvider(Protocol):
    """Protocol for LLM providers."""

    @abstractmethod
    async def chat(
        self,
        messages: list[ChatMessage],
        model: str | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> ChatResponse:
        """Generate a chat completion."""
        ...

    @abstractmethod
    async def chat_stream(
        self,
        messages: list[ChatMessage],
        model: str | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ):
        """Generate a streaming chat completion. Yields content chunks."""
        ...

    @abstractmethod
    async def structured_output(
        self,
        messages: list[ChatMessage],
        response_model: type,
        model: str | None = None,
        temperature: float = 0.0,
    ) -> Any:
        """Generate a structured output parsed into the given Pydantic model."""
        ...


@runtime_checkable
class EmbeddingProvider(Protocol):
    """Protocol for embedding providers."""

    @abstractmethod
    async def embed(self, texts: list[str], model: str | None = None) -> EmbeddingResponse:
        """Generate embeddings for a list of texts."""
        ...

    @abstractmethod
    async def embed_single(self, text: str, model: str | None = None) -> list[float]:
        """Generate embedding for a single text."""
        ...


@runtime_checkable
class VectorStoreProvider(Protocol):
    """Protocol for vector store providers."""

    @abstractmethod
    async def upsert(
        self,
        vectors: list[tuple[str, list[float], dict[str, Any]]],
        namespace: str,
    ) -> int:
        """Upsert vectors into the store. Returns count of upserted vectors."""
        ...

    @abstractmethod
    async def query(
        self,
        vector: list[float],
        namespace: str,
        top_k: int = 10,
        filter: dict[str, Any] | None = None,
        include_metadata: bool = True,
        include_values: bool = False,
    ) -> VectorSearchResponse:
        """Query the vector store for similar vectors."""
        ...

    @abstractmethod
    async def delete(
        self,
        ids: list[str],
        namespace: str,
    ) -> int:
        """Delete vectors by ID. Returns count of deleted vectors."""
        ...

    @abstractmethod
    async def delete_namespace(self, namespace: str) -> bool:
        """Delete all vectors in a namespace."""
        ...

    @abstractmethod
    async def health_check(self) -> bool:
        """Check if the vector store is accessible."""
        ...


# =============================================================================
# OpenAI LLM Provider Implementation
# =============================================================================


class OpenAIProvider:
    """OpenAI LLM provider implementation."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._client = None

    @property
    def client(self):
        """Lazy-initialize the OpenAI client."""
        if self._client is None:
            from openai import AsyncOpenAI

            self._client = AsyncOpenAI(
                api_key=self.settings.openai_api_key,
                base_url=self.settings.openai_base_url,
            )
        return self._client

    async def chat(
        self,
        messages: list[ChatMessage],
        model: str | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> ChatResponse:
        """Generate a chat completion."""
        openai_messages = [{"role": m.role, "content": m.content} for m in messages]

        kwargs = {
            "model": model or self.settings.llm_model,
            "messages": openai_messages,
            "temperature": temperature,
        }
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens
        if response_format is not None:
            kwargs["response_format"] = response_format

        response = await self.client.chat.completions.create(**kwargs)

        return ChatResponse(
            content=response.choices[0].message.content or "",
            model=response.model,
            usage={
                "prompt_tokens": response.usage.prompt_tokens if response.usage else 0,
                "completion_tokens": response.usage.completion_tokens if response.usage else 0,
                "total_tokens": response.usage.total_tokens if response.usage else 0,
            }
            if response.usage
            else None,
        )

    async def chat_stream(
        self,
        messages: list[ChatMessage],
        model: str | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ):
        """Generate a streaming chat completion."""
        openai_messages = [{"role": m.role, "content": m.content} for m in messages]

        kwargs = {
            "model": model or self.settings.llm_model,
            "messages": openai_messages,
            "temperature": temperature,
            "stream": True,
        }
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens

        stream = await self.client.chat.completions.create(**kwargs)

        async for chunk in stream:
            if chunk.choices and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content

    async def structured_output(
        self,
        messages: list[ChatMessage],
        response_model: type,
        model: str | None = None,
        temperature: float = 0.0,
    ) -> Any:
        """Generate a structured output parsed into the given Pydantic model."""
        # Build schema for response_format.
        # Some providers (Azure/OpenAI strict json_schema mode) require every
        # property to be present in "required" — including fields that have
        # defaults in the Pydantic model. We lift the optional/defaulted fields
        # into "required" and adjust the JSON schema accordingly so those
        # providers accept it.
        schema = response_model.model_json_schema()

        properties = schema.get("properties", {})
        required = set(schema.get("required", []))

        def _make_required(props: dict, req: set[str]) -> None:
            for name, prop_schema in props.items():
                req.add(name)
                # If the field is optional (has a default), remove the
                # "default" so providers that reject unknown/optional keys
                # don't complain. "anyOf with null" is also replaced by a
                # plain type to keep strict mode happy.
                prop_schema.pop("default", None)
                if "anyOf" in prop_schema:
                    non_null = [t for t in prop_schema["anyOf"] if t.get("type") != "null"]
                    if non_null:
                        first = non_null[0]
                        prop_schema.clear()
                        prop_schema.update(first)
                # Recurse into nested objects
                if prop_schema.get("type") == "object" and "properties" in prop_schema:
                    nested_req = set(prop_schema.get("required", []))
                    _make_required(prop_schema["properties"], nested_req)
                    prop_schema["required"] = sorted(nested_req)

        _make_required(properties, required)
        schema["required"] = sorted(required)

        response = await self.chat(
            messages=messages,
            model=model,
            temperature=temperature,
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": response_model.__name__,
                    "schema": schema,
                },
            },
        )

        return response_model.model_validate_json(response.content)


# =============================================================================
# OpenAI Embedding Provider Implementation
# =============================================================================


class OpenAIEmbeddingProvider:
    """OpenAI embedding provider implementation."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._client = None

    @property
    def client(self):
        """Lazy-initialize the OpenAI client."""
        if self._client is None:
            from openai import AsyncOpenAI

            self._client = AsyncOpenAI(
                api_key=self.settings.openai_api_key,
                base_url=self.settings.openai_base_url,
            )
        return self._client

    async def embed(self, texts: list[str], model: str | None = None) -> EmbeddingResponse:
        """Generate embeddings for a list of texts."""
        response = await self.client.embeddings.create(
            model=model or self.settings.embedding_model,
            input=texts,
        )

        return EmbeddingResponse(
            embeddings=[d.embedding for d in response.data],
            model=response.model,
            usage={
                "prompt_tokens": response.usage.prompt_tokens if response.usage else 0,
                "total_tokens": response.usage.total_tokens if response.usage else 0,
            }
            if response.usage
            else None,
        )

    async def embed_single(self, text: str, model: str | None = None) -> list[float]:
        """Generate embedding for a single text."""
        response = await self.embed([text], model)
        return response.embeddings[0]


# =============================================================================
# Pinecone Vector Store Provider Implementation
# =============================================================================


class PineconeProvider:
    """Pinecone vector store provider implementation."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._index = None

    @property
    def index(self):
        """Lazy-initialize the Pinecone index."""
        if self._index is None:
            from pinecone import Pinecone

            pc = Pinecone(api_key=self.settings.pinecone_api_key)
            self._index = pc.Index(self.settings.pinecone_index)
        return self._index

    async def upsert(
        self,
        vectors: list[tuple[str, list[float], dict[str, Any]]],
        namespace: str,
    ) -> int:
        """Upsert vectors into Pinecone."""
        # Convert to Pinecone format
        pinecone_vectors = [
            {"id": vec_id, "values": vector, "metadata": metadata}
            for vec_id, vector, metadata in vectors
        ]

        # Pinecone upsert is synchronous, run in thread pool
        import asyncio

        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            None,
            lambda: self.index.upsert(vectors=pinecone_vectors, namespace=namespace),
        )

        return result.upserted_count

    async def query(
        self,
        vector: list[float],
        namespace: str,
        top_k: int = 10,
        filter: dict[str, Any] | None = None,
        include_metadata: bool = True,
        include_values: bool = False,
    ) -> VectorSearchResponse:
        """Query Pinecone for similar vectors."""
        import asyncio

        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            None,
            lambda: self.index.query(
                vector=vector,
                namespace=namespace,
                top_k=top_k,
                filter=filter,
                include_metadata=include_metadata,
                include_values=include_values,
            ),
        )

        results = [
            VectorSearchResult(
                id=match.id,
                score=match.score,
                metadata=match.metadata or {},
                text=match.metadata.get("text") if match.metadata else None,
            )
            for match in result.matches
        ]

        return VectorSearchResponse(results=results, namespace=namespace)

    async def delete(
        self,
        ids: list[str],
        namespace: str,
    ) -> int:
        """Delete vectors by ID."""
        import asyncio

        loop = asyncio.get_event_loop()
        await loop.run_in_executor(
            None,
            lambda: self.index.delete(ids=ids, namespace=namespace),
        )

        return len(ids)  # Pinecone doesn't return count, assume all deleted

    async def delete_namespace(self, namespace: str) -> bool:
        """Delete all vectors in a namespace."""
        import asyncio

        loop = asyncio.get_event_loop()
        await loop.run_in_executor(
            None,
            lambda: self.index.delete(delete_all=True, namespace=namespace),
        )
        return True

    async def health_check(self) -> bool:
        """Check if Pinecone is accessible."""
        try:
            import asyncio

            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, lambda: self.index.describe_index_stats())
            return True
        except Exception:
            return False


# =============================================================================
# Factory Functions
# =============================================================================


def create_llm_provider(settings: Settings) -> LLMProvider:
    """Create an LLM provider based on settings."""
    if settings.llm_provider == "openai":
        return OpenAIProvider(settings)
    raise ValueError(f"Unknown LLM provider: {settings.llm_provider}")


def create_embedding_provider(settings: Settings) -> EmbeddingProvider:
    """Create an embedding provider based on settings."""
    if settings.embedding_provider == "openai":
        return OpenAIEmbeddingProvider(settings)
    raise ValueError(f"Unknown embedding provider: {settings.embedding_provider}")


def create_vector_store_provider(settings: Settings) -> VectorStoreProvider:
    """Create a vector store provider based on settings."""
    # For now, only Pinecone is supported
    return PineconeProvider(settings)
