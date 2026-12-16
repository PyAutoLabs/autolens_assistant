"""
Regression tests for the call-argument check's signature cache (autolens_assistant#202).

`resolve("al.Imaging.from_fits")` returns a bound method, and Python builds a new
bound method on every attribute access and frees it straight after. CPython then
hands the freed id to the next object it allocates, so a cache keyed by `id(obj)`
gave one classmethod the signature of another. The release wiki-currency check
reported valid calls as "unexpected keyword argument" (#199, #200, #201), a
different call each time.
"""

from __future__ import annotations

import importlib.util
import inspect
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VALIDATOR = ROOT / "autoassistant" / "audit_skill_apis.py"


def _load_validator_module():
    spec = importlib.util.spec_from_file_location(
        "audit_skill_apis_signature_cache_under_test", VALIDATOR
    )
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod  # dataclasses resolve fields via sys.modules
    spec.loader.exec_module(mod)
    return mod


class _Imaging:
    @classmethod
    def from_fits(cls, pixel_scales, psf_path=None):
        pass


class _Mask:
    @classmethod
    def circular(cls, radius):
        pass


def test_transient_bound_methods_each_get_their_own_signature():
    mod = _load_validator_module()
    mod._signature_cache.clear()

    # Each attribute access makes a new bound method that is freed straight
    # after the call, so the second lookup can reuse the first one's id.
    first = mod._signature_of(_Imaging.from_fits)
    second = mod._signature_of(_Mask.circular)

    assert list(first.parameters) == ["pixel_scales", "psf_path"]
    assert list(second.parameters) == ["radius"]


def test_repeated_lookups_of_one_method_hit_the_cache():
    mod = _load_validator_module()
    mod._signature_cache.clear()

    mod._signature_of(_Imaging.from_fits)
    mod._signature_of(_Imaging.from_fits)

    assert len(mod._signature_cache) == 1


def test_unhashable_callable_is_not_cached():
    mod = _load_validator_module()
    mod._signature_cache.clear()

    class Unhashable:
        __hash__ = None

        def __call__(self, x):
            pass

    sig = mod._signature_of(Unhashable())

    assert sig == inspect.signature(Unhashable())
    assert mod._signature_cache == {}
