"""Security regression tests: the file vault must resist path traversal.

These tests pin the containment guarantees of core.file_manager:
parent-directory escapes, absolute paths outside the vault, and
percent-encoded traversal strings are all rejected, while legitimate
nested paths inside the vault keep working.
"""
import pytest

from core.file_manager import FileManager, VaultAccessError


@pytest.fixture()
def fm(tmp_path):
    """A FileManager over a temp vault containing docs/a.txt."""
    root = tmp_path / "vault"
    root.mkdir()
    docs = root / "docs"
    docs.mkdir()
    (docs / "a.txt").write_text("content", encoding="utf-8")
    return FileManager([str(root)])


def test_parent_directory_escape_is_rejected(fm):
    """'../outside' must not resolve outside the vault root."""
    with pytest.raises(VaultAccessError):
        fm.resolve("../outside")


def test_absolute_path_outside_root_is_rejected(fm, tmp_path):
    """An absolute path outside the vault must be rejected."""
    with pytest.raises(VaultAccessError):
        fm.resolve(str(tmp_path / "outside_secret"))


def test_encoded_traversal_string_is_rejected(fm):
    """'..%2f' style encoded traversal is rejected before any I/O."""
    with pytest.raises(VaultAccessError):
        fm.resolve("..%2f..%2foutside")


def test_nested_file_inside_vault_resolves(fm):
    """A legitimate nested path inside the vault still works."""
    resolved = fm.resolve("docs/a.txt")
    assert resolved.is_file()


def test_deleting_a_vault_root_is_refused(fm):
    """The vault root itself is protected from deletion."""
    with pytest.raises(VaultAccessError):
        fm.delete("")
