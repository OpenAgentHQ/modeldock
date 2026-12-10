"""Shared reporting for alias collisions found while indexing a catalogue."""

from __future__ import annotations

import logging
from typing import Sequence

from modeldock.common.errors import AliasCollisionError
from modeldock.domain.alias import AliasCollision

__all__ = ["warn_alias_collisions"]


def warn_alias_collisions(logger: logging.Logger, collisions: Sequence[AliasCollision]) -> None:
    """Log one actionable warning per rejected duplicate alias.

    A collision is a data problem, not a reason to abandon the catalogue: the
    first mapping is kept (deterministic resolution) and the duplicate alias is
    reported so it can be renamed upstream.
    """
    for collision in collisions:
        logger.warning(
            "%s",
            AliasCollisionError(
                alias=collision.alias, owner=collision.owner, rejected=collision.rejected
            ),
        )
