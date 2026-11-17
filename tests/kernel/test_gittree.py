"""Files read from a git commit (ADR 0029 §1): `pernocta.gittree`, through `pernocta.files`."""

from __future__ import annotations

from pathlib import Path

import pytest

from pernocta import files
from pernocta.gittree import GitError, Objects, Tree, commit_of, history
from tests.support import commit_all


def _history(root: Path) -> str:
    """A commit with `top.txt`, `a/two.txt`, `a/b/one.txt` and a link; then the working tree
    changes `one.txt`, removes `two.txt` and adds `new.txt`."""
    (root / "a" / "b").mkdir(parents=True)
    (root / "top.txt").write_text("top\n", "utf-8")
    (root / "a" / "two.txt").write_text("two\n", "utf-8")
    (root / "a" / "b" / "one.txt").write_text("one\n", "utf-8")
    (root / "link").symlink_to("top.txt")
    first = commit_all(root, "first")
    (root / "a" / "b" / "one.txt").write_text("changed\n", "utf-8")
    (root / "a" / "two.txt").unlink()
    (root / "new.txt").write_text("new\n", "utf-8")
    return first


def test_files_are_read_from_the_commit(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    tree = Tree(root, _history(root))
    with files.from_tree(tree):
        assert files.read_text(root / "a" / "b" / "one.txt") == "one\n"
        assert files.is_file(root / "a" / "two.txt") and files.is_dir(root / "a")
        assert not files.exists(root / "new.txt")
        assert not files.exists(root / "link")  # links can't be followed in a commit
        assert files.iterdir(root) == [root / "a", root / "top.txt"]
        assert files.iterdir(root / "top.txt") == []
        assert files.committed(root / "top.txt") and files.committed(root)
        with pytest.raises(FileNotFoundError):
            files.read_bytes(root / "new.txt")
        with pytest.raises(FileNotFoundError):
            files.read_bytes(root / "a")
    assert files.read_text(root / "a" / "b" / "one.txt") == "changed\n"
    assert not files.committed(root / "top.txt")
    tree.close()


def test_walking_a_commit_is_like_walking_the_disk(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    tree = Tree(root, _history(root))
    with files.from_tree(tree):
        walked = [(d.relative_to(root).as_posix(), s, n) for d, s, n in files.walk(root)]
        assert walked == [
            (".", ["a"], ["top.txt"]),
            ("a", ["b"], ["two.txt"]),
            ("a/b", [], ["one.txt"]),
        ]
        pruned: list[str] = []
        for directory, subdirectories, _ in files.walk(root):
            pruned.append(directory.relative_to(root).as_posix())
            subdirectories[:] = [d for d in subdirectories if d != "b"]
        assert pruned == [".", "a"]
        assert list(files.walk(root / "nowhere")) == []


def test_paths_outside_the_commit_are_read_from_disk(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    tree = Tree(root, _history(root), outside=[root / "a"])
    elsewhere = tmp_path / "elsewhere.txt"
    elsewhere.write_text("disk\n", "utf-8")
    with files.from_tree(tree):
        assert files.read_text(root / "a" / "b" / "one.txt") == "changed\n"
        assert files.read_text(elsewhere) == "disk\n"
        assert files.read_text(root / "top.txt") == "top\n"
        assert not files.committed(root / "a" / "b" / "one.txt")


def test_revisions_name_commits(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    first = _history(root)
    assert commit_of(root, "HEAD") == first == commit_of(root, first[:10])
    assert commit_of(root, "main") == first
    for rev in ("nothing", "-x", "HEAD~5"):
        with pytest.raises(GitError):
            commit_of(root, rev)


def test_objects_by_name(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    first = _history(root)
    objects = Objects(root)
    assert objects.read(f"{first}:a/b/one.txt") == b"one\n"
    assert objects.read(f"{first}:new.txt") is None
    assert objects.read(f"{first}:a") is None  # a tree, not a blob
    assert objects.read("nothing") is None
    objects.close()
    assert objects.read(f"{first}:top.txt") == b"top\n"  # started again
    objects.close()


def test_history(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    first = _history(root)
    second = commit_all(root, "second")
    (root / "top.txt").write_text("changed\n", "utf-8")
    third = commit_all(root, "third")
    commits = list(history(root, ["a"]))
    assert [(c.sha, c.parent, c.subject) for c in commits] == [
        (second, first, "second"),
        (first, None, "first"),
    ]
    assert commits[0].files == (("M", "a/b/one.txt"), ("D", "a/two.txt"))  # only under `a`
    assert commits[1].files == (("A", "a/b/one.txt"), ("A", "a/two.txt"))
    assert [c.sha for c in history(root, ["top.txt"])] == [third, first]
    assert commits[0].author == "tester" and commits[0].date[:4].isdigit()
