"""Tree-sitter grammars (ADR 0020 §1): fetched explicitly, never during a check.

Grammars come from `tree-sitter-language-pack`, at the version pernocta pins. That version
names one release, whose manifest pins each platform's bundle of grammars by SHA-256;
the package checks it when it downloads. pernocta keeps the bundle in its own cache
directory, and only `fetch` (`pernocta pack fetch`) downloads. Everything else asks only
what is on disk: a grammar that isn't there is unavailable, and what depends on it is
unknown (P14).
"""

from __future__ import annotations

import os
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Protocol, get_args

import platformdirs
import tree_sitter
import tree_sitter_language_pack as language_pack
from tree_sitter_language_pack import SupportedLanguage

GRAMMAR_NAMES: frozenset[str] = frozenset(get_args(SupportedLanguage))
PACKAGE_VERSION: str = language_pack.__version__


class GrammarUnavailable(LookupError):
    """A grammar that isn't fetched, or that pernocta doesn't have."""


class GrammarSource(Protocol):
    """Where grammars come from. Neither method may use the network."""

    def available(self) -> frozenset[str]:
        """The grammars that can be loaded now."""
        ...

    def load(self, name: str) -> tree_sitter.Language:
        """The grammar `name`. Raises GrammarUnavailable if it can't be loaded now."""
        ...


def default_grammars_dir() -> Path:
    """`PERNOCTA_GRAMMARS_DIR`, or the user's cache directory for pernocta."""
    configured = os.environ.get("PERNOCTA_GRAMMARS_DIR")
    if configured:
        return Path(configured)
    return Path(platformdirs.user_cache_dir("pernocta")) / "grammars"


class LanguagePack:
    """Grammars from `tree-sitter-language-pack`, cached in one directory."""

    def __init__(self, cache_dir: Path) -> None:
        self.cache_dir = cache_dir

    def _configure(self) -> None:
        # Sets where the package looks; downloads nothing.
        language_pack.configure(language_pack.PackConfig(cache_dir=str(self.cache_dir)))

    def available(self) -> frozenset[str]:
        self._configure()
        # A listing of the cache directory: never the network.
        return frozenset(language_pack.downloaded_languages())

    def load(self, name: str) -> tree_sitter.Language:
        if name not in GRAMMAR_NAMES:
            raise GrammarUnavailable(f"pernocta has no grammar {name!r}")
        if name not in self.available():
            raise GrammarUnavailable(
                f"grammar {name!r} isn't fetched: `pernocta pack fetch` fetches it"
            )
        # Fetched, so this loads from the cache without downloading (ADR 0020 §1).
        return language_pack.get_language(name)  # pyright: ignore[reportArgumentType]

    def fetch(self, names: Iterable[str]) -> tuple[list[str], list[str]]:
        """Download the grammars not yet fetched: (fetched now, fetched already). This is
        the one place pernocta uses the network for grammars."""
        wanted = sorted(set(names))
        unknown = [n for n in wanted if n not in GRAMMAR_NAMES]
        if unknown:
            raise GrammarUnavailable(f"pernocta has no grammar {', '.join(map(repr, unknown))}")
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        present = self.available()
        missing = [n for n in wanted if n not in present]
        if missing:
            language_pack.download(missing)
        return missing, [n for n in wanted if n in present]


class Preloaded:
    """Grammars given as loaded languages: for tests, and for embedding pernocta."""

    def __init__(self, languages: Mapping[str, tree_sitter.Language]) -> None:
        self.languages = dict(languages)

    def available(self) -> frozenset[str]:
        return frozenset(self.languages)

    def load(self, name: str) -> tree_sitter.Language:
        try:
            return self.languages[name]
        except KeyError:
            raise GrammarUnavailable(f"grammar {name!r} isn't available") from None


# The process's grammar source. Pack code is loaded once per process (registry/code.py),
# so the grammars it reads are chosen once per process too; tests swap them with `use`.
_current: GrammarSource | None = None


def current() -> GrammarSource:
    global _current
    if _current is None:
        _current = LanguagePack(default_grammars_dir())
    return _current


def use(source: GrammarSource | None) -> GrammarSource | None:
    """Make `source` the process's grammar source (None: the default); returns the last."""
    global _current
    previous, _current = _current, source
    return previous
