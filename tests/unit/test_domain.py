"""Unit tests for the domain layer (pure, no I/O)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from modeldock.domain.alias import ModelAlias, normalize_alias
from modeldock.domain.errors import AliasResolutionError
from modeldock.domain.model import (
    Capability,
    Category,
    ModelInfo,
    ModelRef,
    ModelSpec,
    ModelVariant,
    RuntimeBackend,
    RuntimeStatus,
)
from modeldock.domain.source import SourceInfo, SourceTrust


def test_capability_from_value_case_insensitive() -> None:
    assert Capability.from_value("CHAT") == Capability.CHAT
    assert Capability.from_value("vision") == Capability.VISION


def test_capability_from_value_invalid() -> None:
    with pytest.raises(ValueError):
        Capability.from_value("telepathy")


def test_category_from_value() -> None:
    assert Category.from_value("coding") == Category.CODING
    with pytest.raises(ValueError):
        Category.from_value("nonsense")


def test_category_descriptions() -> None:
    # Pin exact wording so accidental rewording is caught in CI.
    expected = {
        Category.CHAT: "General-purpose conversational models",
        Category.CODING: "Models optimized for code generation and completion",
        Category.EMBEDDING: "Models that convert text into vector representations",
        Category.VISION: "Models that understand images and text",
        Category.REASONING: "Models optimized for multi-step reasoning",
        Category.INSTRUCT: "Models tuned to follow instructions",
    }

    assert {category: category.description for category in Category} == expected


def test_backend_from_value() -> None:
    assert RuntimeBackend.from_value("OLLAMA") == RuntimeBackend.OLLAMA
    assert RuntimeBackend.from_value("vllm") == RuntimeBackend.VLLM


def test_model_ref_parse_name_only() -> None:
    ref = ModelRef.parse("llama3")
    assert ref.name == "llama3"
    assert ref.tag == "latest"


def test_model_ref_parse_name_and_tag() -> None:
    ref = ModelRef.parse("llama3:8b")
    assert ref.name == "llama3"
    assert ref.tag == "8b"
    assert ref.qualified_name() == "llama3:8b"


def test_model_ref_parse_empty_raises() -> None:
    with pytest.raises(AliasResolutionError):
        ModelRef.parse("")


def test_model_ref_parse_invalid() -> None:
    with pytest.raises(AliasResolutionError):
        ModelRef.parse(":8b")


def test_model_spec_default_variant() -> None:
    spec = ModelSpec(
        name="x",
        category=Category.CHAT,
        variants=[ModelVariant(tag="8b"), ModelVariant(tag="70b")],
        default_tag="8b",
    )
    assert spec.default_variant().tag == "8b"


def test_model_spec_no_default_variant() -> None:
    spec = ModelSpec(name="x", category=Category.CHAT, default_tag="missing")
    assert spec.default_variant() is None


def test_alias_normalization_lowercases() -> None:
    assert normalize_alias("Llama3") == "llama3"


def test_alias_normalization_strips_separators() -> None:
    assert normalize_alias("Llama-3_8B") == "llama38b"


def test_alias_normalization_strips_whitespace() -> None:
    assert normalize_alias(" Llama 3 ") == "llama3"


def test_alias_matches_query() -> None:
    spec = ModelSpec(
        name="llama3",
        aliases=["llama-3"],
        category=Category.CHAT,
        capabilities=[Capability.CHAT],
        description="Meta chat model",
    )
    assert ModelAlias.matches_query(spec, "llama")
    assert ModelAlias.matches_query(spec, "chat")
    assert ModelAlias.matches_query(spec, "meta")
    assert not ModelAlias.matches_query(spec, "vision")


def test_alias_resolve_success(fake_registry: object) -> None:
    spec = ModelAlias.resolve("llama3", fake_registry)
    assert spec.name == "llama3"


def test_alias_resolve_unknown_raises(fake_registry: object) -> None:
    with pytest.raises(AliasResolutionError):
        ModelAlias.resolve("does-not-exist", fake_registry)


def test_model_ref_is_immutable() -> None:
    ref = ModelRef.parse("llama3")

    with pytest.raises(ValidationError):
        ref.name = "changed"


def test_model_variant_is_immutable() -> None:
    variant = ModelVariant(tag="8b")

    with pytest.raises(ValidationError):
        variant.tag = "70b"


def test_model_spec_collections_are_immutable() -> None:
    spec = ModelSpec(
        name="llama",
        category=Category.CHAT,
        aliases=["llama3"],
    )

    with pytest.raises(AttributeError):
        spec.aliases.append("new-alias")


def test_model_info_is_immutable() -> None:
    info = ModelInfo.from_ref(ModelRef.parse("llama3"), ["latest"])

    with pytest.raises(ValidationError):
        info.name = "changed"


def test_model_info_collections_are_immutable() -> None:
    info = ModelInfo.from_ref(ModelRef.parse("llama3"), ["latest"])

    with pytest.raises(AttributeError):
        info.installed_tags.append("8b")

    with pytest.raises(AttributeError):
        info.capabilities.append(Capability.EMBED)


def test_runtime_status_is_immutable() -> None:
    status = RuntimeStatus(backend=RuntimeBackend.OLLAMA)

    with pytest.raises(ValidationError):
        status.available = True


def test_runtime_status_loaded_models_are_immutable() -> None:
    status = RuntimeStatus(
        backend=RuntimeBackend.OLLAMA,
        loaded_models=["llama3:8b"],
    )

    with pytest.raises(AttributeError):
        status.loaded_models.append("mistral")


def test_source_info_is_immutable() -> None:
    info = SourceInfo(
        name="Ollama Official",
        trust=SourceTrust.OFFICIAL,
        live=True,
    )

    with pytest.raises(ValidationError):
        info.name = "Changed"


def test_model_spec_is_immutable() -> None:
    spec = ModelSpec(
        name="llama",
        category=Category.CHAT,
    )

    with pytest.raises(ValidationError):
        spec.name = "changed"
