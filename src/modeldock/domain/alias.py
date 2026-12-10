"""Domain alias-resolution helpers — re-exported for convenience."""

from __future__ import annotations

import re
from typing import Dict, Iterable, List, Optional

from pydantic import BaseModel

from modeldock.domain.model import ModelAlias, ModelSpec

__all__ = ["AliasCollision", "AliasIndex", "ModelAlias", "normalize_alias"]


def normalize_alias(value: str) -> str:
    """Normalize a model alias for deterministic matching."""
    return re.sub(r"[-_\s]+", "", value.strip().lower())


def _alias_key(value: str) -> str:
    """Return the case-insensitive lookup key used by ``AliasIndex``."""
    return value.strip().lower()


class AliasCollision(BaseModel):
    """One alias claimed by two different models.

    ``owner`` already resolves through the alias; ``rejected`` asked for the
    same alias afterwards. Reported instead of silently overwriting a mapping,
    so duplicate aliases are visible rather than order-dependent.
    """

    alias: str
    owner: str
    rejected: str


class AliasIndex:
    """Case-insensitive alias -> canonical model name index.

    Canonical names are registered before aliases, so a model's own name always
    resolves to that model and can never be shadowed by another model's alias.
    The first registration of an alias wins: a later model asking for the same
    alias is recorded as an ``AliasCollision`` and ignored. That keeps
    resolution deterministic - it depends only on catalogue order - instead of
    letting whichever entry happened to be indexed last silently win.
    """

    def __init__(self) -> None:
        self._by_alias: Dict[str, str] = {}
        self.collisions: List[AliasCollision] = []

    @classmethod
    def build(cls, specs: Iterable[ModelSpec]) -> AliasIndex:
        """Index ``specs`` in order, collecting alias collisions as they occur."""
        ordered = list(specs)
        index = cls()
        index._register_names(ordered)
        index._register_aliases(ordered)
        return index

    def _register_names(self, specs: List[ModelSpec]) -> None:
        for spec in specs:
            key = _alias_key(spec.name)
            if key:
                self._by_alias[key] = spec.name

    def _register_aliases(self, specs: List[ModelSpec]) -> None:
        for spec in specs:
            for alias in spec.aliases:
                key = _alias_key(alias)
                if not key:
                    continue
                owner = self._by_alias.get(key)
                if owner is not None and owner != spec.name:
                    self.collisions.append(
                        AliasCollision(alias=alias, owner=owner, rejected=spec.name)
                    )
                    continue
                self._by_alias[key] = spec.name

    def resolve(self, alias: str) -> Optional[str]:
        """Return the canonical model name for ``alias``, or ``None``."""
        return self._by_alias.get(_alias_key(alias))

    def as_dict(self) -> Dict[str, str]:
        """Return a copy of the alias -> canonical-name mapping."""
        return dict(self._by_alias)
