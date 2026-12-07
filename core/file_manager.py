"""Vault-sandboxed file operations for the TEKA EYE host.

Every path offered to paired devices must live inside one of the
approved vault roots configured on the host. Containment is validated
against fully resolved real paths (symlinks included), and encoded
traversal attempts (``..%2f``, ``%2e%2e``, ``..\\``) are rejected
outright before any filesystem access.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Union

PathLike = Union[str, os.PathLike]

# Windows reserved device names: creating files with these names (even
# with an extension) targets device objects instead of the filesystem.
_RESERVED_WINDOWS_NAMES = frozenset(
    {"con", "prn", "aux", "nul", *{f"com{i}" for i in range(1, 10)}, *{f"lpt{i}" for i in range(1, 10)}}
)


class VaultAccessError(Exception):
    """Raised when a requested path escapes the approved vault roots."""


class FileManager:
    """File operations restricted to configured vault roots."""

    MAX_SEARCH_DEPTH = 3
    MAX_SEARCH_RESULTS = 200

    def __init__(self, vault_roots: list[str]) -> None:
        """Pin the sandbox roots; at least one root is required."""
        if not vault_roots:
            raise ValueError("FileManager requires at least one vault root")
        self._roots: list[Path] = []
        for entry in vault_roots:
            root = Path(entry).expanduser().resolve()
            try:
                root.mkdir(parents=True, exist_ok=True)
            except OSError:
                pass  # roots may be on removable media that is not mounted yet
            self._roots.append(root)

    @property
    def roots(self) -> list[Path]:
        """Return a copy of the approved vault root paths."""
        return list(self._roots)

    @staticmethod
    def _contains_encoded_traversal(text: str) -> bool:
        lowered = text.lower()
        return "..%2f" in lowered or "%2e%2e" in lowered or "..\\" in lowered

    @staticmethod
    def _validate_leaf_name(path: Path) -> None:
        """Reject unsafe leaf names for created/renamed entries.

        Blocks control characters, quotes, Windows reserved device
        names, and trailing dots/spaces (which Windows silently strips,
        enabling surprise collisions).
        """
        name = path.name
        if not name or name in (".", ".."):
            raise VaultAccessError("Empty path segment is not permitted")
        if any(ord(char) < 32 for char in name) or '"' in name:
            raise VaultAccessError("Control characters and quotes are not permitted in filenames")
        if name != name.rstrip(" ."):
            raise VaultAccessError("Trailing dots or spaces are not permitted in filenames")
        if name.split(".")[0].lower() in _RESERVED_WINDOWS_NAMES:
            raise VaultAccessError(f"Reserved system name is not permitted: {name}")

    def resolve(self, rel_or_abs: PathLike) -> Path:
        """Resolve a path to a real location inside a vault root.

        Relative paths are tried against each vault root in order;
        absolute paths must already be contained. Raises
        VaultAccessError when the path escapes every root.
        """
        text = str(rel_or_abs)
        if self._contains_encoded_traversal(text):
            raise VaultAccessError("Encoded parent-directory traversal is not permitted")
        raw = Path(text)
        candidates = [raw] if raw.is_absolute() else [root / raw for root in self._roots]
        for candidate in candidates:
            try:
                resolved = candidate.resolve()
            except OSError:
                continue
            for root in self._roots:
                if resolved == root or resolved.is_relative_to(root):
                    return resolved
        raise VaultAccessError(f"Path escapes the approved vault roots: {text}")

    def _stat_entry(self, path: Path, relative_to: Path) -> dict | None:
        try:
            stat = path.lstat()
        except OSError:
            return None
        kind = "dir" if path.is_dir() else "file"
        return {
            "name": path.name,
            "kind": kind,
            "size": stat.st_size if kind == "file" else 0,
            "mtime": float(stat.st_mtime),
            "path": str(path.relative_to(relative_to)),
        }

    def list_dir(self, rel: PathLike) -> list[dict]:
        """List directory entries sorted dirs-first then by name."""
        target = self.resolve(rel)
        if not target.exists():
            raise FileNotFoundError(f"Directory not found: {rel}")
        if not target.is_dir():
            raise NotADirectoryError(f"Not a directory: {rel}")
        entries = []
        for child in target.iterdir():
            entry = self._stat_entry(child, target)
            if entry:
                entries.append(entry)
        entries.sort(key=lambda item: (item["kind"] != "dir", item["name"].lower()))
        return entries

    def mkdir(self, rel: PathLike) -> Path:
        """Create a directory (and parents) inside a vault root."""
        path = self.resolve(rel)
        self._validate_leaf_name(path)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def rename(self, rel: PathLike, destination: PathLike) -> Path:
        """Rename within the vault; the destination must not exist."""
        source = self.resolve(rel)
        target = self.resolve(destination)
        self._validate_leaf_name(target)
        if target.exists():
            raise FileExistsError(f"Destination already exists: {destination}")
        source.rename(target)
        return target

    def delete(self, rel: PathLike) -> None:
        """Delete a file or directory tree; vault roots are protected."""
        path = self.resolve(rel)
        if path in self._roots:
            raise VaultAccessError("Refusing to delete a vault root")
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()

    def copy(self, rel: PathLike, destination: PathLike) -> Path:
        """Copy a file or directory tree inside the vault."""
        source = self.resolve(rel)
        target = self.resolve(destination)
        self._validate_leaf_name(target)
        if target.exists():
            raise FileExistsError(f"Destination already exists: {destination}")
        if source.is_dir():
            return shutil.copytree(source, target)
        shutil.copy2(source, target)
        return target

    def move(self, rel: PathLike, destination: PathLike) -> Path:
        """Move a file or directory tree inside the vault."""
        source = self.resolve(rel)
        target = self.resolve(destination)
        self._validate_leaf_name(target)
        if target.exists():
            raise FileExistsError(f"Destination already exists: {destination}")
        shutil.move(str(source), str(target))
        return target

    def search(
        self,
        rel: PathLike,
        query: str,
        max_depth: int = MAX_SEARCH_DEPTH,
        max_results: int = MAX_SEARCH_RESULTS,
    ) -> list[dict]:
        """Recursive case-insensitive substring search from a vault path.

        Results are bounded by depth (default 3) and count (default 200)
        to keep remote searches cheap on large trees.
        """
        needle = query.strip().lower()
        if not needle:
            raise ValueError("Search query must not be empty")
        base = self.resolve(rel)
        if not base.is_dir():
            raise NotADirectoryError(f"Not a directory: {rel}")
        results: list[dict] = []
        base_depth = len(base.parts)
        for current, dirnames, filenames in os.walk(base, onerror=lambda _err: None):
            current_path = Path(current)
            depth = len(current_path.parts) - base_depth
            if depth >= max(1, max_depth):
                dirnames[:] = []
            for name in dirnames + filenames:
                if needle not in name.lower():
                    continue
                entry = self._stat_entry(current_path / name, base)
                if entry:
                    results.append(entry)
                    if len(results) >= max(1, max_results):
                        return results
        return results
