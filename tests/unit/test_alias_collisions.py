"""Tests for alias collision detection while indexing registries (issue #80).

A duplicate alias must not be silently overwritten: the collision is detected
at load, reported with an actionable message, and resolution stays
deterministic (the first registration wins, canonical names always win over
another model's alias).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import MagicMock

from modeldock.adapters.registry import base as base_module
from modeldock.adapters.registry import bundled as bundled_module
from modeldock.adapters.registry.base import CachedCatalogRegistry
from modeldock.adapters.registry.bundled import BundledRegistry, catalog_entry_to_spec
from modeldock.adapters.registry.remote import RemoteRegistry
from modeldock.common.errors import AliasCollisionError, AliasResolutionError
from modeldock.domain.alias import AliasCollision, AliasIndex
from modeldock.domain.model import Category, ModelRef, ModelSpec
from modeldock.domain.source import SourceTrust


def _spec(name: str, aliases: List[str]) -> ModelSpec:
    return ModelSpec(name=name, aliases=aliases, category=Category.CHAT)


def _entry(name: str, aliases: List[str]) -> Dict[str, Any]:
    return {
        "name": name,
        "aliases": aliases,
        "category": "chat",
        "capabilities": ["chat"],
        "default_tag": "latest",
    }


class _FakeLiveCatalog(CachedCatalogRegistry):
    """Minimal live source so the shared base indexing path is exercised."""

    def __init__(self, models: List[Dict[str, Any]], cache_dir: Path) -> None:
        self._models = models
        super().__init__(
            cache_dir,
            "fake_catalog.json",
            "registry.fake",
            source_name="Fake",
            source_trust=SourceTrust.CUSTOM,
        )

    def _fetch_from_network(self) -> List[Dict[str, Any]]:
        return self._models

    def _load_cache(self) -> None:
        return None

    def _to_spec(self, raw: Dict[str, Any]) -> ModelSpec:
        return catalog_entry_to_spec(raw)


# ---------------------------------------------------------------------------
# Pure alias index
# ---------------------------------------------------------------------------


def test_collision_keeps_first_mapping_and_reports_it() -> None:
    index = AliasIndex.build([_spec("alpha", ["shared"]), _spec("beta", ["shared"])])

    assert index.collisions == [AliasCollision(alias="shared", owner="alpha", rejected="beta")]
    assert index.resolve("shared") == "alpha"
    assert index.resolve("SHARED") == "alpha"


def test_clean_aliases_resolve_without_collisions() -> None:
    index = AliasIndex.build([_spec("alpha", ["a", "Alpha-One"]), _spec("beta", ["b"])])

    assert index.collisions == []
    assert index.resolve("ALPHA-ONE") == "alpha"
    assert index.resolve("b") == "beta"
    assert index.resolve("missing") is None


def test_model_name_wins_over_another_models_alias() -> None:
    index = AliasIndex.build([_spec("alpha", ["beta"]), _spec("beta", [])])

    assert index.resolve("beta") == "beta"
    assert index.collisions == [AliasCollision(alias="beta", owner="beta", rejected="alpha")]


def test_alias_collision_error_message_is_actionable() -> None:
    err = AliasCollisionError("shared", "alpha", "beta")

    assert isinstance(err, AliasResolutionError)
    message = str(err)
    assert "'shared'" in message
    assert "'alpha'" in message
    assert "'beta'" in message
    assert "Rename one of the aliases" in message


# ---------------------------------------------------------------------------
# Registries: bundled catalogue
# ---------------------------------------------------------------------------


def test_bundled_registry_warns_and_resolves_deterministically(monkeypatch: Any) -> None:
    logger = MagicMock()
    monkeypatch.setattr(bundled_module, "get_logger", lambda _name: logger)
    monkeypatch.setattr(
        bundled_module,
        "_load_catalog",
        lambda: [_entry("alpha", ["shared"]), _entry("beta", ["shared", "own"])],
    )

    registry = BundledRegistry()

    assert registry.get(ModelRef.parse("shared")).name == "alpha"
    assert registry.get(ModelRef.parse("beta")).name == "beta"
    assert registry.get(ModelRef.parse("own")).name == "beta"
    warnings = [call.args[-1] for call in logger.warning.call_args_list]
    assert len(warnings) == 1
    assert isinstance(warnings[0], AliasCollisionError)
    assert "'shared'" in str(warnings[0])
    assert "'alpha'" in str(warnings[0])
    assert "'beta'" in str(warnings[0])


def test_bundled_registry_has_no_warnings_without_collisions(monkeypatch: Any) -> None:
    logger = MagicMock()
    monkeypatch.setattr(bundled_module, "get_logger", lambda _name: logger)
    monkeypatch.setattr(
        bundled_module,
        "_load_catalog",
        lambda: [_entry("alpha", ["a"]), _entry("beta", ["b"])],
    )

    registry = BundledRegistry()

    assert registry.get(ModelRef.parse("a")).name == "alpha"
    assert registry.get(ModelRef.parse("b")).name == "beta"
    assert logger.warning.call_args_list == []


# ---------------------------------------------------------------------------
# Registries: shared cached base and remote overlay
# ---------------------------------------------------------------------------


def test_cached_catalog_registry_reports_collisions(monkeypatch: Any, tmp_path: Path) -> None:
    logger = MagicMock()
    monkeypatch.setattr(base_module, "get_logger", lambda _name: logger)
    registry = _FakeLiveCatalog([_entry("alpha", ["shared"]), _entry("beta", ["shared"])], tmp_path)

    assert registry.get(ModelRef.parse("shared")).name == "alpha"
    warnings = [call.args[-1] for call in logger.warning.call_args_list]
    assert len(warnings) == 1
    assert isinstance(warnings[0], AliasCollisionError)


def test_remote_alias_cannot_shadow_a_bundled_alias(monkeypatch: Any, tmp_path: Path) -> None:
    logger = MagicMock()
    monkeypatch.setattr(base_module, "get_logger", lambda _name: logger)
    monkeypatch.setattr(RemoteRegistry, "_load_cache", lambda _self: None)
    monkeypatch.setattr(
        RemoteRegistry,
        "_fetch_from_network",
        lambda _self: [_entry("intruder", ["llama-3"])],
    )

    registry = RemoteRegistry("https://example.com/catalog.json", cache_dir=tmp_path)

    # The shipped alias still points at its own model; the intruding model
    # remains addressable by its canonical name.
    assert registry.get(ModelRef.parse("llama-3")).name == "llama3"
    assert registry.get(ModelRef.parse("intruder")).name == "intruder"
    assert [s.name for s in registry.list_all()].count("llama3") == 1
    assert any("llama-3" in str(call.args[-1]) for call in logger.warning.call_args_list)
