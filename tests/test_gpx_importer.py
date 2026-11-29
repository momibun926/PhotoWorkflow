"""GPX取り込み（Google ドライブのフォルダ → from_camera）。"""

import json
import os
import time

import pytest

from modules import gpx_importer
from modules.gpx_importer import GpxImportError, import_gpx_files, load_options, run_gpx_import

DAY = 86400


@pytest.fixture
def env(tmp_path, make_config):
    """取り込み元（drive）と取り込み先（from_camera）を作り、config を返す。"""
    drive = tmp_path / "drive"
    dest = tmp_path / "from_camera"
    drive.mkdir()
    dest.mkdir()
    config = make_config(gpx_import={"source_dir": str(drive), "first_run_days": 7})
    return drive, dest, config


def put(folder, name, text="<gpx/>", age_days=0.0, now=None):
    """ファイルを作り、更新日時を age_days 日前にする。"""
    path = folder / name
    path.write_text(text, encoding="utf-8")
    t = (now or time.time()) - age_days * DAY
    os.utime(path, (t, t))
    return path


def names(folder):
    return sorted(p.name for p in folder.iterdir())


def test_options_default_history_next_to_config(tmp_path, make_config):
    options = load_options(make_config(gpx_import={"source_dir": "G:\\x"}))
    assert options.history_file == (tmp_path / "gpx_import_history.json").resolve()
    assert options.first_run_days == 7
    assert options.extensions == {".gpx"}


def test_options_unset_source(make_config):
    assert load_options(make_config()).source_dir is None
    assert load_options(make_config(gpx_import={"source_dir": "  "})).source_dir is None


def test_options_invalid_days(make_config):
    assert load_options(make_config(gpx_import={"source_dir": "x", "first_run_days": "abc"})).first_run_days == 7
    assert load_options(make_config(gpx_import={"source_dir": "x", "first_run_days": -1})).first_run_days == 7


def test_first_run_imports_only_recent(env):
    """初回は first_run_days 以内のものだけ取り込み、古いものは取り込み済みとして記録する。"""
    drive, dest, config = env
    put(drive, "20261129.gpx", age_days=0)
    put(drive, "20261127.gpx", age_days=2)
    put(drive, "20240101.gpx", age_days=700)
    put(drive, "memo.txt", age_days=0)  # GPX 以外は対象外
    options = load_options(config)

    result = import_gpx_files(dest, options)
    assert result.first_run
    assert result.imported == ["20261127.gpx", "20261129.gpx"]
    assert result.baseline == 1
    assert names(dest) == ["20261127.gpx", "20261129.gpx"]

    history = json.loads(options.history_file.read_text(encoding="utf-8"))
    assert set(history["files"]) == {"20240101.gpx", "20261127.gpx", "20261129.gpx"}

    # 2回目は何も取り込まない
    again = import_gpx_files(dest, options)
    assert not again.first_run and again.copied == [] and again.up_to_date == 3


def test_new_file_after_first_run_is_imported_even_if_old(env):
    """2回目以降は、更新日時が古くても履歴に無いファイルは取り込む。"""
    drive, dest, config = env
    options = load_options(config)
    import_gpx_files(dest, options)  # 空のフォルダで初回
    put(drive, "20200505.gpx", age_days=1000)
    assert import_gpx_files(dest, options).imported == ["20200505.gpx"]


def test_deleted_from_dest_is_not_imported_again(env):
    """from_camera から消しても、取り込み済みのファイルは取り込み直さない。"""
    drive, dest, config = env
    put(drive, "a.gpx")
    options = load_options(config)
    import_gpx_files(dest, options)
    (dest / "a.gpx").unlink()
    assert import_gpx_files(dest, options).copied == []
    assert names(dest) == []


def test_updated_file_is_imported_again(env):
    """同じ名前で上げ直されたファイル（サイズか更新日時が変わった）は取り込み直し、上書きする。"""
    drive, dest, config = env
    put(drive, "a.gpx", "<gpx>1</gpx>")
    options = load_options(config)
    import_gpx_files(dest, options)
    put(drive, "a.gpx", "<gpx>1 and 2</gpx>")
    result = import_gpx_files(dest, options)
    assert result.updated == ["a.gpx"] and result.imported == []
    assert (dest / "a.gpx").read_text(encoding="utf-8") == "<gpx>1 and 2</gpx>"


def test_existing_same_file_is_recorded_without_copy(env):
    drive, dest, config = env
    put(drive, "a.gpx", "<gpx/>")
    put(dest, "a.gpx", "<gpx/>", age_days=3)
    result = import_gpx_files(dest, load_options(config))
    assert result.already_present == ["a.gpx"] and result.copied == []
    assert abs((dest / "a.gpx").stat().st_mtime - (time.time() - 3 * DAY)) < 5  # 書き換えていない


def test_existing_different_file_is_not_overwritten(env):
    """中身の違う同名ファイルは上書きせず、記録もしない（消せば次回取り込まれる）。"""
    drive, dest, config = env
    put(drive, "a.gpx", "<gpx>drive</gpx>")
    put(dest, "a.gpx", "<gpx>mine, longer</gpx>")
    options = load_options(config)
    result = import_gpx_files(dest, options)
    assert result.conflicts == ["a.gpx"]
    assert (dest / "a.gpx").read_text(encoding="utf-8") == "<gpx>mine, longer</gpx>"

    (dest / "a.gpx").unlink()
    assert import_gpx_files(dest, options).imported == ["a.gpx"]


def test_copy_failure_is_not_recorded(env, monkeypatch):
    """コピーに失敗したファイルは記録せず、中途半端なファイルも残さない。次回また取り込む。"""
    drive, dest, config = env
    put(drive, "a.gpx")
    put(drive, "b.gpx")
    options = load_options(config)
    real_copy = gpx_importer.shutil.copy2

    def flaky_copy(src, dst):
        if str(src).endswith("a.gpx"):
            open(dst, "w").close()
            raise OSError("ネットワークに接続できません")
        return real_copy(src, dst)

    monkeypatch.setattr(gpx_importer.shutil, "copy2", flaky_copy)
    result = import_gpx_files(dest, options)
    assert list(result.failed) == ["a.gpx"] and result.imported == ["b.gpx"]
    assert names(dest) == ["b.gpx"]

    monkeypatch.setattr(gpx_importer.shutil, "copy2", real_copy)
    assert import_gpx_files(dest, options).imported == ["a.gpx"]


def test_extension_case_and_config(tmp_path, make_config):
    drive = tmp_path / "drive"
    dest = tmp_path / "from_camera"
    drive.mkdir()
    dest.mkdir()
    put(drive, "A.GPX")
    put(drive, "b.log")
    config = make_config(gpx_import={"source_dir": str(drive)}, file_types={"gpx_extensions": [".gpx", ".log"]})
    assert import_gpx_files(dest, load_options(config)).imported == ["A.GPX", "b.log"]


def test_missing_source_raises(env, tmp_path, make_config):
    _, dest, _ = env
    config = make_config(gpx_import={"source_dir": str(tmp_path / "nothing")})
    with pytest.raises(GpxImportError, match="Google Drive for desktop"):
        import_gpx_files(dest, load_options(config))


def test_broken_history_raises(env):
    """履歴が壊れていたら、初回扱いで古いログをまとめて取り込まないよう止める。"""
    drive, dest, config = env
    put(drive, "a.gpx", age_days=100)
    options = load_options(config)
    options.history_file.write_text("{broken", encoding="utf-8")
    with pytest.raises(GpxImportError, match="取り込み履歴"):
        import_gpx_files(dest, options)
    assert names(dest) == []


def test_run_gpx_import_screen(env, capsys):
    drive, dest, config = env
    put(drive, "20261129.gpx")
    assert run_gpx_import(dest, config) is True
    out = capsys.readouterr().out
    assert "【開始】GPX取り込み" in out and "取り込んだGPX   : 1 件" in out and "20261129.gpx" in out
    assert names(dest) == ["20261129.gpx"]

    assert run_gpx_import(dest, config) is True
    assert "新しいGPXはありません" in capsys.readouterr().out


def test_run_gpx_import_unset_is_skipped(tmp_path, make_config, capsys):
    (tmp_path / "from_camera").mkdir()
    assert run_gpx_import(tmp_path / "from_camera", make_config()) is True
    assert "スキップ" in capsys.readouterr().out


def test_run_gpx_import_missing_source_fails(tmp_path, make_config, capsys):
    (tmp_path / "from_camera").mkdir()
    config = make_config(gpx_import={"source_dir": str(tmp_path / "G_drive")})
    assert run_gpx_import(tmp_path / "from_camera", config) is False
    assert "見つかりません" in capsys.readouterr().out


def test_step_is_first_and_automatic():
    import main

    steps = main.build_steps()
    assert [s.key for s in steps][:2] == ["gpx_import", "gps_tag"]
    assert steps[0].requires_confirmation is False and steps[0].abort_on_failure is False
