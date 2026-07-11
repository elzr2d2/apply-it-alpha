"""set_master_cv.replace_master() and its CLI wrapper — through the public function/CLI,
ROOT sandboxed. This is the ONLY sanctioned path to profile/cv_master.md outside a human's own
edit (still gated by .claude/hooks/protect_master.py's approval prompt)."""
import json
import sys

import pytest

import set_master_cv

CV_TEXT = "# Jordan Rivers\n\n## Summary\nSome truthful summary.\n"


def master_path(root):
    return root / "profile" / "cv_master.md"


def test_refuses_without_confirmed(sandbox, tmp_path):
    content = tmp_path / "new_cv.md"
    content.write_text(CV_TEXT, encoding="utf-8")

    with pytest.raises(ValueError):
        set_master_cv.replace_master(content, confirmed=False)

    assert not master_path(sandbox).exists()


def test_rejects_empty_content(sandbox, tmp_path):
    content = tmp_path / "empty.md"
    content.write_text("", encoding="utf-8")

    with pytest.raises(ValueError):
        set_master_cv.replace_master(content, confirmed=True)

    assert not master_path(sandbox).exists()


def test_rejects_content_with_no_headings(sandbox, tmp_path):
    content = tmp_path / "no_heading.md"
    content.write_text("just a paragraph, no structure at all", encoding="utf-8")

    with pytest.raises(ValueError):
        set_master_cv.replace_master(content, confirmed=True)

    assert not master_path(sandbox).exists()


def test_missing_content_path_raises(sandbox, tmp_path):
    with pytest.raises(FileNotFoundError):
        set_master_cv.replace_master(tmp_path / "does_not_exist.md", confirmed=True)


def test_writes_master_when_confirmed_and_valid(sandbox, tmp_path):
    content = tmp_path / "new_cv.md"
    content.write_text(CV_TEXT, encoding="utf-8")

    result = set_master_cv.replace_master(content, confirmed=True, note="test replace")

    assert master_path(sandbox).read_text(encoding="utf-8") == CV_TEXT
    assert result["master"].replace("\\", "/") == "profile/cv_master.md"
    assert result["backup"] is None  # nothing existed to back up
    assert result["note"] == "test replace"


def test_backs_up_existing_master_before_overwriting(sandbox, tmp_path):
    old_text = "# Old Master\n\n## Summary\nOld content.\n"
    master_path(sandbox).parent.mkdir(parents=True, exist_ok=True)
    master_path(sandbox).write_text(old_text, encoding="utf-8")

    content = tmp_path / "new_cv.md"
    content.write_text(CV_TEXT, encoding="utf-8")

    result = set_master_cv.replace_master(content, confirmed=True)

    assert master_path(sandbox).read_text(encoding="utf-8") == CV_TEXT
    assert result["backup"] is not None
    backup_path = sandbox / result["backup"]
    assert backup_path.exists()
    assert backup_path.read_text(encoding="utf-8") == old_text
    assert backup_path.name.startswith("cv_master.backup.")


def test_cli_refuses_without_confirmed_flag(sandbox, tmp_path, monkeypatch, capsys):
    content = tmp_path / "new_cv.md"
    content.write_text(CV_TEXT, encoding="utf-8")

    monkeypatch.setattr(sys, "argv", ["set_master_cv.py", str(content)])
    rc = set_master_cv.main()

    assert rc != 0
    assert not master_path(sandbox).exists()
    assert "Refusing" in capsys.readouterr().err


def test_cli_writes_master_with_confirmed_flag(sandbox, tmp_path, monkeypatch, capsys):
    content = tmp_path / "new_cv.md"
    content.write_text(CV_TEXT, encoding="utf-8")

    monkeypatch.setattr(sys, "argv", ["set_master_cv.py", str(content), "--confirmed"])
    rc = set_master_cv.main()

    assert rc == 0
    assert master_path(sandbox).read_text(encoding="utf-8") == CV_TEXT
    printed = json.loads(capsys.readouterr().out)
    assert printed["master"].replace("\\", "/") == "profile/cv_master.md"
