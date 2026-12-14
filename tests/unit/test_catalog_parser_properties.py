"""Property-based tests for catalog entry parsing."""

from copy import deepcopy

import pytest
from hypothesis import given
from hypothesis import strategies as st

from modeldock.adapters.registry.bundled import catalog_entry_to_spec
from modeldock.domain.model import Capability, Category, ModelSpec, RuntimeBackend


@given(
    name=st.text(min_size=1),
    category=st.sampled_from(list(Category)),
)
def test_catalog_parser_accepts_valid_name_and_category(
    name: str,
    category: Category,
) -> None:
    raw = {
        "name": name,
        "category": category.value,
    }

    spec = catalog_entry_to_spec(raw)

    assert isinstance(spec, ModelSpec)
    assert spec.name == name
    assert spec.category == category


@given(
    capabilities=st.lists(
        st.sampled_from(list(Capability)),
        max_size=6,
    ),
    backends=st.lists(
        st.sampled_from(list(RuntimeBackend)),
        max_size=6,
    ),
)
def test_catalog_parser_converts_capabilities_and_backends(
    capabilities: list[Capability],
    backends: list[RuntimeBackend],
) -> None:
    raw = {
        "name": "test-model",
        "category": "chat",
        "capabilities": [c.value for c in capabilities],
        "backend_hints": [b.value for b in backends],
    }

    spec = catalog_entry_to_spec(raw)

    assert spec.capabilities == tuple(capabilities)
    assert spec.backend_hints == tuple(backends)


@given(
    name=st.text(min_size=1),
    category=st.sampled_from(list(Category)),
    capabilities=st.lists(st.sampled_from(list(Capability)), max_size=6),
    backends=st.lists(st.sampled_from(list(RuntimeBackend)), max_size=6),
)
def test_catalog_parser_does_not_modify_input(
    name: str,
    category: Category,
    capabilities: list[Capability],
    backends: list[RuntimeBackend],
) -> None:
    raw = {
        "name": name,
        "category": category.value,
        "capabilities": [c.value for c in capabilities],
        "backend_hints": [b.value for b in backends],
    }

    original = deepcopy(raw)

    catalog_entry_to_spec(raw)

    assert raw == original


@given(
    name=st.text(min_size=1),
    category=st.sampled_from(list(Category)),
)
def test_catalog_parser_applies_model_defaults(
    name: str,
    category: Category,
) -> None:
    raw = {
        "name": name,
        "category": category.value,
    }

    spec = catalog_entry_to_spec(raw)

    assert spec.aliases == ()
    assert spec.capabilities == ()
    assert spec.default_tag == "latest"
    assert spec.variants == ()
    assert spec.description == ""
    assert spec.backend_hints == ()
    assert spec.source is None


@pytest.mark.parametrize(
    "raw",
    [
        {"name": "test-model", "category": "invalid-category"},
        {
            "name": "test-model",
            "category": "chat",
            "capabilities": ["invalid-capability"],
        },
        {
            "name": "test-model",
            "category": "chat",
            "backend_hints": ["invalid-backend"],
        },
    ],
)
def test_catalog_parser_rejects_invalid_enum_values(
    raw: dict[str, object],
) -> None:
    with pytest.raises(ValueError):
        catalog_entry_to_spec(raw)


@given(
    invalid_category=st.text(min_size=1).filter(
        lambda value: value.strip().lower() not in {category.value for category in Category}
    )
)
def test_catalog_parser_rejects_generated_invalid_categories(
    invalid_category: str,
) -> None:
    raw = {
        "name": "test-model",
        "category": invalid_category,
    }

    with pytest.raises(ValueError):
        catalog_entry_to_spec(raw)


@given(
    invalid_capability=st.text(min_size=1).filter(
        lambda value: value.strip().lower() not in {capability.value for capability in Capability}
    )
)
def test_catalog_parser_rejects_generated_invalid_capabilities(
    invalid_capability: str,
) -> None:
    raw = {
        "name": "test-model",
        "category": "chat",
        "capabilities": [invalid_capability],
    }

    with pytest.raises(ValueError):
        catalog_entry_to_spec(raw)


@given(
    invalid_backend=st.text(min_size=1).filter(
        lambda value: value.strip().lower() not in {backend.value for backend in RuntimeBackend}
    )
)
def test_catalog_parser_rejects_generated_invalid_backends(
    invalid_backend: str,
) -> None:
    raw = {
        "name": "test-model",
        "category": "chat",
        "backend_hints": [invalid_backend],
    }

    with pytest.raises(ValueError):
        catalog_entry_to_spec(raw)
