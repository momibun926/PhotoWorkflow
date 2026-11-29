"""GPX取り込み: Google ドライブ（Drive for desktop）のフォルダから、新しい GPX を from_camera へコピーする。

Google Drive for desktop を入れると、マイドライブが G:\\マイドライブ のように PC のフォルダとして見える。
そのフォルダ（config.json の gpx_import.source_dir）にある GPX のうち、まだ取り込んでいないものだけを
from_camera にコピーする。取り込んだファイルは履歴ファイル（gpx_import.history_file）に記録し、
from_camera から GPX を消した後も、同じファイルをもう一度取り込まないようにする。

  - 新しいファイル: 履歴に無いファイル
  - 更新されたファイル: 履歴にあるが、サイズか更新日時が変わったファイル（同じ日のログを上げ直した場合など）
  - 初回（履歴ファイルが無いとき）: 最近 first_run_days 日以内に更新されたファイルだけを取り込み、
    それより古いファイルは「取り込み済み」として履歴に記録する（過去のログをまとめて取り込まないため）

処理の関数 import_gpx_files() は画面に表示せず、結果（GpxImportResult）を返す。
画面に表示するのはステップの入口 run_gpx_import() だけ。
"""

import json
import logging
import os
import shutil
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import console, constants
from .logging_config import ON_SCREEN

logger = logging.getLogger(__name__)

TITLE = "GPX取り込み"

#: 履歴ファイルの書式の版（書式を変えたときに古い履歴を見分けるため）
HISTORY_VERSION = 1

#: 履歴ファイルの既定の名前（相対パスは config.json のあるフォルダ基準）
DEFAULT_HISTORY_FILE = "gpx_import_history.json"

#: 初回に取り込む範囲の既定値（日）
DEFAULT_FIRST_RUN_DAYS = 7

#: 更新日時の比較の許容誤差（秒）。ファイルシステムによって更新日時の精度が違うため
MTIME_TOLERANCE = 2.0

#: サマリーに表示するファイル名の最大件数
MAX_LIST_FILES = 20


class GpxImportError(Exception):
    """取り込み元フォルダが無いなど、取り込み全体を続けられないエラー。"""


@dataclass
class GpxImportOptions:
    """config.json の gpx_import セクションの内容。"""

    source_dir: Optional[Path]          # 取り込み元（Google ドライブのフォルダ）。None なら未設定
    history_file: Path                  # 取り込み済みの記録
    first_run_days: int = DEFAULT_FIRST_RUN_DAYS
    extensions: frozenset = field(default_factory=lambda: frozenset(constants.GPX_EXTENSIONS))


@dataclass
class GpxImportResult:
    """取り込みの結果。ファイル名の一覧で持つ。"""

    imported: List[str] = field(default_factory=list)          # 新しく取り込んだ
    updated: List[str] = field(default_factory=list)           # 更新されていたので取り込み直した
    already_present: List[str] = field(default_factory=list)   # from_camera に同じファイルがあった（コピーせず記録だけ）
    conflicts: List[str] = field(default_factory=list)         # from_camera に中身の違う同名ファイルがあり、取り込まなかった
    failed: Dict[str, str] = field(default_factory=dict)       # コピーに失敗した → 理由
    baseline: int = 0                                           # 初回に「取り込み済み」として記録した古いファイルの数
    first_run: bool = False
    up_to_date: int = 0                                         # 取り込み済みで変更のないファイルの数

    @property
    def copied(self) -> List[str]:
        return self.imported + self.updated


# ------------------------------------------------------------------
# 設定
# ------------------------------------------------------------------
def load_options(config: Any) -> GpxImportOptions:
    """config.json から取り込みの設定を読む。

    source_dir が無い・空なら source_dir=None（このステップは何もしない）。
    """
    section = (config.get("gpx_import", {}) if config is not None else {}) or {}

    source = str(section.get("source_dir") or "").strip()
    source_dir = Path(source) if source else None

    history_value = section.get("history_file") or DEFAULT_HISTORY_FILE
    if config is not None and hasattr(config, "config_path"):
        # 相対パスは config.json のあるフォルダ基準（どこから起動しても同じ履歴を使うため）
        history_path = Path(str(history_value))
        if not history_path.is_absolute():
            history_path = Path(config.config_path).resolve().parent / history_path
    else:
        history_path = Path(str(history_value))

    days_value = section.get("first_run_days", DEFAULT_FIRST_RUN_DAYS)
    try:
        days = int(days_value)
        if days < 0:
            raise ValueError
    except (TypeError, ValueError):
        logger.warning("gpx_import.first_run_days の値が不正なため既定値 %d を使います: %r",
                       DEFAULT_FIRST_RUN_DAYS, days_value)
        days = DEFAULT_FIRST_RUN_DAYS

    extensions = constants.GPX_EXTENSIONS
    if config is not None and hasattr(config, "get_file_extensions"):
        extensions = config.get_file_extensions()["gpx"]

    return GpxImportOptions(
        source_dir=source_dir,
        history_file=history_path,
        first_run_days=days,
        extensions=frozenset(e.lower() for e in extensions),
    )


# ------------------------------------------------------------------
# 履歴ファイル
# ------------------------------------------------------------------
def _key(name: str) -> str:
    """履歴のキー。Windows ではファイル名の大文字と小文字を区別しないため小文字にする。"""
    return name.lower()


def load_history(path: Path) -> Optional[Dict[str, Dict[str, Any]]]:
    """履歴を読む。ファイルが無ければ None（初回）。

    Raises:
        GpxImportError: ファイルはあるが読めない・書式が違う場合（初回扱いにして古いログを
            まとめて取り込んでしまわないよう、止めて知らせる）
    """
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        files = data["files"]
        if not isinstance(files, dict):
            raise ValueError("files が { } ではありません")
        return files
    except Exception as e:
        raise GpxImportError(
            f"取り込み履歴を読めません: {path}（{e}）。ファイルを直すか、消すと初回として取り込み直します"
        ) from e


def save_history(path: Path, files: Dict[str, Dict[str, Any]]) -> None:
    """履歴を書き込む。途中で止まっても壊れないよう、一時ファイルに書いてから置き換える。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "_comment": "GPX取り込みで取り込んだファイルの記録。消すと次回は初回として扱う（最近のファイルだけ取り込む）",
        "version": HISTORY_VERSION,
        "files": dict(sorted(files.items())),
    }
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _record(stat: os.stat_result, name: str) -> Dict[str, Any]:
    return {
        "name": name,
        "size": stat.st_size,
        "mtime": round(stat.st_mtime, 3),
        "imported_at": datetime.now().isoformat(timespec="seconds"),
    }


def _changed(entry: Dict[str, Any], stat: os.stat_result) -> bool:
    """履歴の記録から、ファイルが変わっているか。"""
    try:
        return (int(entry.get("size", -1)) != stat.st_size
                or abs(float(entry.get("mtime", 0)) - stat.st_mtime) > MTIME_TOLERANCE)
    except (TypeError, ValueError):
        return True


# ------------------------------------------------------------------
# 取り込み
# ------------------------------------------------------------------
def list_source_files(source_dir: Path, extensions) -> List[Path]:
    """取り込み元フォルダ直下の GPX（拡張子は大文字小文字を区別しない）。名前順。"""
    if not source_dir.is_dir():
        raise GpxImportError(
            f"取り込み元のフォルダが見つかりません: {source_dir}"
            "（Google Drive for desktop が起動しているか、config.json の gpx_import.source_dir を確認してください）"
        )
    files = [p for p in source_dir.iterdir() if p.is_file() and p.suffix.lower() in extensions]
    return sorted(files, key=lambda p: p.name.lower())


def _copy_file(src: Path, dest: Path) -> None:
    """一時ファイルにコピーしてから名前を変える（Google ドライブからの読み込みが途中で失敗しても、
    中途半端な GPX を from_camera に残さないため）。コピー後にサイズを確かめる。"""
    tmp = dest.with_name(dest.name + ".part")
    try:
        shutil.copy2(src, tmp)
        expected = src.stat().st_size
        actual = tmp.stat().st_size
        if actual != expected:
            raise OSError(f"コピー後のサイズが違います（元 {expected} バイト / コピー {actual} バイト）")
        os.replace(tmp, dest)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def import_gpx_files(
    dest_dir: Path,
    options: GpxImportOptions,
    now: Optional[float] = None,
    on_start=None,
    on_file=None,
) -> GpxImportResult:
    """取り込み元から新しい GPX を dest_dir（from_camera）へコピーし、履歴を更新する。画面には表示しない。

    Args:
        dest_dir: コピー先（from_camera）
        options: load_options() の結果。source_dir が None でないこと
        now: 現在時刻（テスト用。None なら time.time()）
        on_start: コピーするファイルの一覧 List[Path] を受け取る関数（進み具合の表示用）
        on_file: (ファイル名, 状態, 問題ありか) を受け取る関数（1件終わるごと）

    Raises:
        GpxImportError: 取り込み元フォルダが無い・履歴を読めない・コピー先が無い場合
    """
    if options.source_dir is None:
        raise GpxImportError("gpx_import.source_dir が設定されていません")
    if not dest_dir.is_dir():
        raise GpxImportError(f"コピー先のフォルダが見つかりません: {dest_dir}")

    now = time.time() if now is None else now
    result = GpxImportResult()
    sources = list_source_files(options.source_dir, options.extensions)
    history = load_history(options.history_file)
    if history is None:
        result.first_run = True
        history = {}
    logger.info("GPX取り込み: 取り込み元 %s に %d 件、履歴 %d 件（%s）",
                options.source_dir, len(sources), len(history), "初回" if result.first_run else "2回目以降")

    # どのファイルをコピーするかを先に決める（進み具合の表示に件数が要るため）
    targets: List[tuple] = []  # (src, stat, 更新か)
    cutoff = now - options.first_run_days * 86400
    for src in sources:
        try:
            stat = src.stat()
        except OSError as e:
            result.failed[src.name] = f"ファイルの情報を読めません: {e}"
            continue
        entry = history.get(_key(src.name))
        if entry is None:
            if result.first_run and stat.st_mtime < cutoff:
                # 初回は古いファイルを取り込まず、取り込み済みとして記録だけする
                history[_key(src.name)] = _record(stat, src.name)
                result.baseline += 1
                continue
            targets.append((src, stat, False))
        elif _changed(entry, stat):
            targets.append((src, stat, True))
        else:
            result.up_to_date += 1

    if on_start is not None:
        on_start([t[0] for t in targets])

    try:
        for src, stat, is_update in targets:
            dest = dest_dir / src.name
            status, problem = "取り込み", False
            try:
                if dest.exists() and not is_update:
                    if dest.stat().st_size == stat.st_size:
                        # 手で置いたものなど、同じファイルが既にある → コピーせず記録だけ
                        result.already_present.append(src.name)
                        history[_key(src.name)] = _record(stat, src.name)
                        status = "既にあり"
                    else:
                        # 中身の違う同名ファイルは上書きしない（記録もしないので、消せば次回取り込まれる）
                        result.conflicts.append(src.name)
                        status, problem = "同名ファイルあり", True
                        logger.warning("GPX取り込み: 同名の別ファイルがあるため取り込みません: %s", dest)
                else:
                    _copy_file(src, dest)
                    history[_key(src.name)] = _record(stat, src.name)
                    (result.updated if is_update else result.imported).append(src.name)
                    status = "取り込み直し" if is_update else "取り込み"
                    logger.info("GPX取り込み: %s -> %s%s", src, dest, "（更新）" if is_update else "")
            except OSError as e:
                result.failed[src.name] = str(e)
                status, problem = "失敗", True
                logger.warning("GPX取り込み: コピー失敗 %s: %s", src, e)
            if on_file is not None:
                on_file(src.name, status, problem)
    finally:
        # 途中で中断（Ctrl+C）しても、取り込めた分は記録しておく
        if result.first_run or result.copied or result.already_present:
            save_history(options.history_file, history)

    return result


# ------------------------------------------------------------------
# ステップの入口（画面表示つき）
# ------------------------------------------------------------------
def _print_summary(options: GpxImportOptions, result: GpxImportResult, started: float) -> None:
    console.summary_start()
    console.item(f"取り込み元      : {options.source_dir}")
    if result.first_run:
        console.item(
            f"初回のため、{options.first_run_days} 日より前の GPX {result.baseline} 件は"
            "取り込み済みとして記録しました（取り込んでいません）"
        )
    console.item(f"取り込んだGPX   : {len(result.imported)} 件")
    console.file_names(result.imported, MAX_LIST_FILES)
    if result.updated:
        console.item(f"更新されていたため取り込み直したGPX: {len(result.updated)} 件")
        console.file_names(result.updated, MAX_LIST_FILES)
    if result.already_present:
        console.item(f"取り込み先に同じファイルがあったGPX: {len(result.already_present)} 件（コピーせず記録のみ）")
    if result.up_to_date:
        console.item(f"取り込み済み    : {result.up_to_date} 件")
    if result.conflicts:
        console.item(console.paint(f"同名の別ファイルがあるため取り込まなかったGPX: {len(result.conflicts)} 件", "warning"))
        console.file_names(result.conflicts, MAX_LIST_FILES)
    if result.failed:
        console.item(console.paint(f"コピーに失敗したGPX: {len(result.failed)} 件", "error"))
        for name, reason in list(result.failed.items())[:MAX_LIST_FILES]:
            console.sub_item(f"{name}: {reason}")
    console.item(f"履歴ファイル    : {options.history_file}")
    console.step_end(TITLE, started)


def run_gpx_import(from_camera_dir: Path, config: Optional[Any] = None) -> bool:
    """Google ドライブのフォルダから新しい GPX を from_camera に取り込み、まとめを画面に表示する。

    Returns:
        取り込めた（取り込むものが無かった場合も含む）、または gpx_import.source_dir が未設定で
        何もしなかった場合は True。取り込み元フォルダが無い・コピーに失敗したファイルがある場合は False
        （後続のステップは続けて実行する）
    """
    started = console.step_start(TITLE)
    logger.info("--- %s ---", TITLE)
    options = load_options(config)

    if options.source_dir is None:
        logger.info("gpx_import.source_dir が未設定のためスキップ")
        console.message("config.json に gpx_import.source_dir が設定されていないため、処理をスキップします。")
        console.step_end(TITLE, started, blank_line_before=False)
        return True

    progress: Optional[console.Progress] = None

    def on_start(targets: List[Path]) -> None:
        nonlocal progress
        if targets:
            progress = console.Progress("GPXを取り込み", len(targets), [p.name for p in targets])
        else:
            console.message("新しいGPXはありません。")

    def on_file(name: str, status: str, problem: bool) -> None:
        if progress is not None:
            progress.item(name, status, problem)

    try:
        try:
            result = import_gpx_files(from_camera_dir, options, on_start=on_start, on_file=on_file)
        except BaseException:
            if progress is not None:
                progress.abort()
            raise
        if progress is not None:
            progress.finish()
    except GpxImportError as e:
        logger.error("GPX取り込みエラー: %s", e, extra=ON_SCREEN)
        console.error(str(e))
        console.step_end(TITLE, started)
        return False
    except Exception as e:
        msg = f"GPXの取り込み中に予期しないエラーが発生しました: {e}"
        logger.error(msg, exc_info=True, extra=ON_SCREEN)
        console.error(msg)
        console.step_end(TITLE, started)
        return False

    _print_summary(options, result, started)
    if result.failed:
        console.warning(f"{len(result.failed)} 件の GPX をコピーできませんでした。次回また取り込みます。")
        return False
    if result.conflicts:
        console.warning("取り込み先に同じ名前の別の GPX があります。不要なら消すと、次回取り込みます。")
    return True
