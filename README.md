# PhotoWorkflow

カメラから取り込んだ写真に位置情報を付け、RAW と JPEG を整理してコピーし、ブログ（note など）に載せるためのフレーム付き画像を作るまでを、まとめて行う写真整理ツールです。

- バージョンと変更履歴: [CHANGELOG.md](CHANGELOG.md)
- 動作環境: Windows（Python 3.9 以上と [ExifTool](https://exiftool.org/)）

## 主な機能

メニューから次の6つのステップを1つずつ、または順にまとめて実行できます。

1. **GPX取り込み**
   - Google ドライブのフォルダ（Google Drive for desktop で PC から見える場所）から、まだ取り込んでいない GPX を `from_camera` にコピーします。
   - 取り込んだファイルは記録しておくので、`from_camera` から GPX を消しても、同じファイルをもう一度取り込みません。
   - 同じ名前で上げ直された GPX（サイズか更新日時が変わったもの）は取り込み直します。
2. **GPS位置情報の書き込み**
   - GPS ロガーなどの GPX ログをもとに、写真（JPEG・RAW）へ位置情報を書き込みます。
   - 既に位置情報がある写真は書き換えません。カメラ時計のずれも補正できます。
   - 付与できなかった写真は、理由（GPX の記録範囲外・撮影日時なし など）とあわせて表示します。
3. **手動GPS情報付与**
   - 地図をクリックして位置を選び、写真へ書き込む GUI ツールです（住所検索にも対応）。
   - 自動で付与できなかった写真に使います。
4. **写真整理・コピー**
   - JPEG を `to_note` と追加のコピー先（Amazon Photos 用フォルダなど）へコピーします。
   - RAW を撮影日ごとのフォルダ（年/月/年月日）へコピーします。
   - コピーに成功したファイルだけを、取り込み元からゴミ箱へ移します。
5. **EXIF抽出・書き出し処理**
   - `to_note` の写真の EXIF を、全タグの一覧（TSV）と写真ごとの `.exif` ファイルに書き出します。
6. **フレーム付与処理**
   - 写真に余白・撮影データ（カメラ・レンズ・F値・シャッタースピード・ISO など）・ロゴを付けます。
   - レイアウトは YAML で自由に決められます。作成済みのものは飛ばし、新しい写真だけを処理します。

どのステップも、写真1枚ごとの進み具合を同じ形で表示し、詳細を `photo_organizer.log` に記録します。

---

## 処理フロー概要

```mermaid
graph TD
    A[カメラ / メディア] -->|取り込み| B[from_camera]
    G[GPX ログ<br>（Google ドライブ）] -->|GPX取り込み| B
    B --> C[GPS位置情報の書き込み]
    C --> D[手動GPS情報付与<br>（自動で付与できなかった写真）]
    D --> E[写真整理・コピー]
    E -->|RAW| F[base/年/月/年月日]
    E -->|JPEG| H[to_note]
    E -->|JPEG| I[追加のコピー先<br>（Amazon Photos 用など）]
    H --> J[EXIF抽出・書き出し処理<br>（TSV / .exif）]
    H --> K[フレーム付与処理]
    K -->|フレーム付き画像| L[note などへ投稿]
```

---

## セットアップ

1. Python 3.9 以上と [ExifTool](https://exiftool.org/) をインストールする。
2. 必要なパッケージをインストールする。

   ```
   pip install -r requirements.txt
   ```

3. `config.example.json` を `config.json` という名前でコピーし、フォルダや exiftool のパスを自分の環境に合わせて書き換える。
   `config.json` は個人の環境に合わせたファイルなので Git の管理対象外（`.gitignore`）にしてある。
4. （任意）フレームにカメラメーカーのロゴを入れる場合は、ロゴ画像（背景が透明な PNG）を `logos` フォルダに置く。
   写真のメーカーに合わせて自動で切り替わる（Nikon → `logos/nikon.png`、Google Pixel → `logos/google.png`。ほかのメーカーは「メーカー名.png」）。
   詳しくは `logos/README.md` と、下の「メーカーごとにロゴを切り替える」を参照。
   ロゴ画像は各社の商標のため、このリポジトリには含めていない。置かなければ、ロゴなしでフレームを作る。

---

## 使い方

```
python main.py
```

起動するとメニューが表示され、実行したいステップを番号で選びます。選んだステップだけを実行し、終わるとメニューに戻ります。

```
==================================================
      写真整理ワークフロー  メニュー
==================================================
  取り込み元: C:\SHARE\Photo\from_camera
    JPEG 120 件 / RAW 120 件 / GPX 2 件
--------------------------------------------------
  [1] GPX取り込み
  [2] GPS位置情報の書き込み
  [3] 手動GPS情報付与
  [4] 写真整理・コピー
  [5] EXIF抽出・書き出し処理
  [6] フレーム付与処理
  [A] 全ステップを順に実行（各ステップの前に確認あり）
  [Q] 終了
--------------------------------------------------
番号を入力してください:
```

### 処理中の表示

どのステップも、写真1枚ごとに進み具合を表示します。表示の形は2通りあり、`config.json` の `display.per_file` で選べます。

**1行を上書き（既定。`"per_file": false`）** — 進み具合のバー・件数・残り時間・今のファイル名を1行で更新します。問題があった写真（失敗・撮影日なしなど）は、その場に警告として1行ずつ残ります。

```
==================================================
 【開始】写真整理・コピー
==================================================
  JPEG をコピー       [####################] 100%  120/120  完了（12秒）
 -> RAW の撮影日を読み取り中...（120 枚）
  [警告] DSC_0077.NEF: unknown に保存（撮影日なし）
  RAW をコピー        [##########----------]  52%   63/120  残り 約6秒  DSC_0063.NEF
```

**1枚ごとに1行（`"per_file": true`）** — 処理した写真を1行ずつ表示します。

```
  [ 1/120]   0%  DSC_0001.NEF  RAW をコピー        完了 → 2026/11/20261101
  [ 2/120]   1%  DSC_0002.NEF  RAW をコピー        unknown に保存（撮影日なし）
  ...
  RAW をコピー: 120/120 件 完了（12秒、うち要確認 1 件）
```

画面ではなくファイルに出力しているとき（タスクスケジューラなど）は、上書きができないため自動で「1枚ごとに1行」になります。
各段階の最後の行の「うち要確認 N 件」は、失敗やスキップなど確認が必要な写真の数です。詳しい記録は `photo_organizer.log` に残ります。

### 文字の色

画面の文字は、内容に合わせて色分けします（文字の色だけで、背景は変えません）。

| 色 | 表示するもの |
|---|---|
| 赤 | エラー、失敗したステップ、中断 |
| 黄 | 警告、「うち要確認 N 件」、無効な入力 |
| 緑 | 完了したステップ、「すべてのワークフロー工程が終了しました！」 |
| シアン | 見出し、メニューの番号、実行中の進み具合のバー |
| 灰色 | 区切り線、注記、実行できないステップ |

`config.json` の `display.color` で変えられます。

- `auto`（既定）: 画面に表示しているときだけ色を付けます。ファイルに出力しているとき（タスクスケジューラなど）、環境変数 `NO_COLOR` があるときは付けません
- `always`: いつも色を付けます
- `never`: 色を付けません

Windows では Windows 10 以降のコンソール（Windows Terminal・PowerShell・コマンドプロンプト）で色が付きます。色が付かずに `←[31m` のような文字が出る場合は `never` にしてください。ログファイル（`photo_organizer.log`）には色のコードは入りません。

- 取り込み元フォルダがなくても、「EXIF抽出・書き出し処理」と「フレーム付与処理」（`to_note` が対象）は実行できます。
- `config.json` の `steps` で無効にしたステップは「※config で無効」と表示され、実行できません。
- ステップ実行中に Ctrl+C を押すと、そのステップを中断してメニューに戻ります。

### コマンドラインオプション

| オプション | 内容 |
|---|---|
| `--step STEP` | メニューを出さずに指定したステップだけを実行（複数指定可。例: `--step gps_tag --step copy`） |
| `--all` | メニューを出さずに全ステップを順に実行（各ステップの前に確認あり） |
| `--yes`, `-y` | メニューを出さずに全ステップを確認なしで実行（タスクスケジューラなど無人実行向け） |
| `--skip STEP` | 全ステップ実行時に指定したステップを飛ばす |
| `--dry-run` | ファイル操作をせず、実行予定のステップだけ表示 |
| `--list-steps` | ステップ名の一覧を表示 |
| `--version` | バージョンを表示 |
| `--config PATH` | 使用する `config.json` を指定（見つからない場合はエラーで終了。省略時は `main.py` のあるフォルダ → カレントディレクトリの順に探す） |

ステップ名: `gpx_import` / `gps_tag` / `manual_gps` / `copy` / `exif_export` / `frame`

## GPX取り込み（Google ドライブから）

GPS ロガーのアプリなどで Google ドライブに上げた GPX を、「GPX取り込み」ステップが `from_camera` にコピーします。
全ステップ実行では GPS位置情報の書き込みの直前に確認なしで実行するので、GPX を手でダウンロードする必要はありません。

1. PC に [Google Drive for desktop](https://www.google.com/drive/download/) を入れ、GPX を上げているアカウントでログインする。
   マイドライブが `G:\マイドライブ` のようにエクスプローラーから見えるようになる。
2. `config.json` の `gpx_import.source_dir` に、GPX を上げているフォルダのパスを書く（例: `"G:\\マイドライブ\\旅行"`）。

```json
"gpx_import": {
  "source_dir": "G:\\マイドライブ\\旅行",
  "history_file": "gpx_import_history.json",
  "first_run_days": 7
}
```

| キー | 内容 |
|---|---|
| `source_dir` | 取り込み元のフォルダ。直下の GPX（拡張子は `file_types.gpx_extensions`）が対象。空なら何もしない |
| `history_file` | 取り込んだ GPX の記録（既定 `gpx_import_history.json`。相対パスは `config.json` のあるフォルダ基準）。Git の管理対象外 |
| `first_run_days` | 初回（記録ファイルが無いとき）に取り込む範囲（既定 7 日）。これより前に更新された GPX は取り込まず、取り込み済みとして記録する（過去の GPX をまとめて取り込まないため） |

- 取り込むのは「記録に無い GPX」と「記録したときからサイズか更新日時が変わった GPX」です。
- `from_camera` に同じ名前で中身の違う GPX がある場合は上書きしません（消すと次回取り込みます）。
- 取り込み元のフォルダが見つからない（Google Drive for desktop が起動していないなど）・コピーに失敗した場合は「失敗」と表示し、残りのステップは続けます。失敗した GPX は記録しないので、次回また取り込みます。
- 記録を消すと、次回は初回として扱います。古い GPX を取り込みたいときは、`from_camera` に手でコピーしてください。
- 使わない場合は `gpx_import.source_dir` を空にするか、`steps.gpx_import` を `false` にします。

## 設定（config.json）

必須の項目と、よく変える項目は `config.example.json` に書いてあります。
次の項目は書かなければ既定値（`modules/constants.py`）を使います。変えたい項目だけを書いてください。

| キー | 内容 |
|---|---|
| `camera_name_rules.replacements` / `removes` / `brand_replacements` | カメラ・レンズ名の表記ゆれ補正（例: `"Z50_2": "Z50II"`）。書いた種類だけ既定値を置き換える |
| `exif_export.target_tags` | EXIF抽出・書き出しで写真ごとの `.exif` に書き出すタグ（順番もこのとおり） |
| `exif_export.tag_labels` | 上のタグの見出し（例: `"ExifIFD:ISO": "ISO感度"`）。書いたタグだけ既定の見出しを置き換える |
| `display.per_file` | 処理中の表示を「1枚ごとに1行」にする（`true`）。既定は `false`（1行を上書き）。上の「処理中の表示」を参照 |
| `display.color` | 文字の色。`auto`（既定）/ `always` / `never`。上の「文字の色」を参照 |
| `frame.workers` | フレーム付与で並列に処理するプロセス数。既定は CPU 数（最大 4）。`1` にすると1枚ずつ処理する |
| `frame.overwrite_existing` | `true` にすると、フレーム付き画像が作成済みの写真も毎回すべて作り直す。既定は `false`（作成済みで、元の写真とレイアウトの YAML より新しいものは飛ばす。YAML を書き換えた後は自動で作り直す） |

例:

```json
"exif_export": {
  "tag_labels": { "ExifIFD:ISO": "ISO感度" }
},
"frame": { "workers": 2 }
```

## フレームのレイアウト設定（YAML）

フレーム付与のフレームは `config.json` の `external_tools.flame_config` で指定した YAML（`standard.yaml` / `black.yaml` など）で見た目を決めます。
従来の書き方はそのまま使えます。さらに次の設定を追加できます（すべて省略可。全項目の例は `custom_example.yaml`）。

YAML 内のフォント・ロゴの相対パスは、YAML のあるフォルダ → `main.py` のあるフォルダの順に探します（起動したフォルダには依存しません）。

長さは、数値なら「写真の長辺に対する比率」、`"80px"` のような文字列ならピクセル数です（`scaling.basis: display` のときは、比率の基準が「表示先での見た目」に合わせた長さになります）。

| セクション | キー | 内容 |
|---|---|---|
| `canvas` | `margins.top` / `bottom` / `left` / `right` | 上下左右の余白を個別に指定（`ratios` より優先） |
| | `aspect_ratio` | キャンバス全体の比率（例: `"1:1"`, `"4:5"`）。足りない分の余白を自動で追加 |
| | `aspect_ratio_portrait` | 縦長写真だけに使う比率 |
| | `aspect_fill` | 高さを足すときの配分: `center` / `bottom` / `top` |
| `scaling` | `basis` | 比率の基準: `long_side`（写真の長辺。既定）/ `display`（note などに貼ったとき、縦写真の文字・ロゴ・余白が横写真と同じ大きさに見えるよう自動調整） |
| | `display_box` | `display` のときの表示枠（幅:高さ）。note は縦長の画像を `"4:5"`（既定）の枠に収めて表示する。`null` なら幅だけで合わせる |
| `layout` | `lines` | 行のリスト（何行でも可）。各行に `text` / `font` / `size` / `color` / `align` / `spacing` を指定 |
| | `align` | 全行の揃え: `left` / `center` / `right` |
| | `align_to` | 揃えの基準: `image`（写真の端）/ `canvas`（キャンバスの端） |
| | `padding_x` | 左右揃えのときの端からの距離 |
| | `text_area` | 文字を置く余白: `bottom` / `top` |
| | `vertical_align` | `padding`（従来どおり `top_padding_ratio`）/ `center`（余白の中央） |
| | `line_spacing` / `y_offset` | 行の間隔・全体の上下位置（比率でも指定でき、画像サイズに合わせて変わる） |
| `logo` | `enabled` | ロゴの表示有無 |
| | `dir` / `makers` / `fallback` | メーカーごとのロゴの切り替え（下の「メーカーごとにロゴを切り替える」を参照） |
| | `path` | `dir` を書かないときに全写真に使うロゴ1枚（従来の方式） |
| | `height` / `height_font_ratio` | ロゴの高さ（直接指定、または1行目の文字サイズ×倍率） |
| | `position` | `left` / `center` / `right` / `text_left` / `text_right`（文字の隣） |
| | `vertical` | `bottom` / `center` / `top` / `text`（文字ブロックの中央） |
| | `offset_x` / `offset_y` / `gap` / `opacity` | 位置の微調整、文字との間隔、不透明度 |
| | `left` / `top` | キャンバス左上からの座標で直接指定（`position` / `vertical` より優先。片方だけでも可） |

### メーカーごとにロゴを切り替える（`logo.dir` / `logo.makers`）

`logo.dir` にロゴのフォルダを書くと、写真の EXIF のメーカー名（Make）を見て、使うロゴを自動で選びます。

```yaml
logo:
  dir: "logos"
  makers:
    nikon: "nikon.png"        # Make に "nikon" が含まれる（NIKON CORPORATION）
    google: "google.png"      # Make に "google" が含まれる（Pixel）
  # fallback: "default.png"   # どれにも当たらないとき（省略するとロゴなし）
```

選び方は次の順です。

1. `makers` のキーが メーカー名に含まれていれば（大文字小文字は区別しない）、そのファイル
2. 無ければ、`dir` の中の「メーカー名の最初の単語.png」（`FUJIFILM` → `fujifilm.png`、`Canon` → `canon.png`）。`.webp` / `.jpg` も探す
3. それも無ければ `fallback`。未指定ならロゴなし（ログに「ロゴがありません」と1回だけ出る）

新しいメーカーに対応するときは、ふつうは `logos` にファイルを置くだけで済みます。
ロゴによって縦横比が違い大きさがそろわないときは、そのメーカーだけ大きさや位置を変えられます。

```yaml
  makers:
    google:
      file: "google.png"
      height_font_ratio: 1.8   # height / offset_x / offset_y / gap / opacity / position / vertical / left / top も書ける
```

文字の行には `{make}` でメーカー名（EXIF の値そのまま）を入れることもできます。

文字の行で使える撮影情報のうち、メーカーによって中身が変わるものは次のとおりです。

| 書き方 | 内容 | 例 |
|---|---|---|
| `{style}` | 仕上げの設定（メーカー共通）。ピクチャーコントロールがあればそれ、無ければ「撮影シーン (撮影処理)」 | Nikon: `Nega_Sun`、Pixel: `Standard (HDR+)` |
| `{white_balance}` | ホワイトバランス。メーカー独自の値を優先し、無ければ標準 EXIF の Auto / Manual | Nikon: `NATURAL AUTO`、Pixel: `Auto` |
| `{picture_control}` | Nikon のピクチャーコントロール（無い機種は `-`） | `NEUTRAL` |
| `{scene}` | 撮影シーン（EXIF の SceneCaptureType） | `Standard` / `Landscape` / `Portrait` / `Night` |
| `{processing}` | 撮影処理（EXIF の Software から取り出したもの。知っている名前だけ） | `HDR+` |
| `{make}` | メーカー名（EXIF の値そのまま） | `Google` |
| `{focal_length}` | 焦点距離。`focal_length.equivalent_35mm` に書いたメーカーは35mm換算 | Nikon: `35`、Pixel: `4.53` |
| `{focal_length_35mm}` | 35mm換算の焦点距離（exiftool の計算値、無ければ EXIF の FocalLengthIn35mmFormat。無ければ空） | `24`、`52.5` |
| `{focal_length_text}` | 単位付きの焦点距離。35mmより小さいセンサー（Nikon DX など）は換算値を ( ) で付ける | DX: `35mm (52.5mm)`、FX: `35mm`、Pixel: `4.53mm (24mm)` |

スマホ（Pixel 10a は実焦点距離 4.53mm、換算 24mm）も、Nikon DX と同じく `4.53mm (24mm)` と表示されます。換算値だけにしたいメーカーは `equivalent_35mm` に書きます。

```yaml
focal_length:
  show_equivalent: "crop"       # crop: DX など35mmより小さいセンサーだけ換算を付ける / always / never
  equivalent_format: "{focal_length}mm ({focal_length_35mm}mm)"
  equivalent_35mm: []           # ここに書いたメーカー（例: ["google"]）は換算値だけ（大文字小文字は区別しない）
```

DX か FX かは、機種名ではなく「換算値 ÷ 実焦点距離」が 1.1 以上かどうかで判定します（DX は約1.5、FX は1.0）。
機種を登録する必要はなく、FX 機を DX クロップで撮った写真も換算値が付きます。
`dir` を書かない場合は、従来どおり `logo.path` の1枚をすべての写真に使います。

### 縦写真の文字の大きさを横写真にそろえる（`scaling`）

比率の基準が写真の長辺のままだと、縦写真では長辺が長いぶん文字・ロゴ・下の余白が大きくなります。
note は記事の幅に合わせて画像を縮小し、縦長の画像はさらに 幅:高さ = 4:5 の枠に収まるよう小さく表示するため、貼ると縦写真の文字が横写真より大きく見えます。

```yaml
scaling:
  basis: "display"
  display_box: "4:5"
```

と書くと、出来上がったキャンバスを note と同じように表示したときに、横写真と同じ大きさに見えるよう縦写真の基準を自動で決めます。横写真の見た目は変わりません。
`"80px"` や `line_spacing_px` のようなピクセル指定は調整されないため、`display` を使うときは比率（`line_spacing` など）で書いてください。

`layout.lines` を書いた場合は `layout.top` / `layout.bottom` と `fonts.main_size` / `sub_size` は不要です。
テンプレートに存在しない項目（例: `{unknown}`）は空文字になり、処理は止まりません。

## 地図ライブラリの更新

手動GPS付与ツールの地図は、ライブラリ（Leaflet と住所検索の Leaflet Control Geocoder）を
版番号を固定して読み込み、`integrity`（ファイルのハッシュ値）で中身が差し替えられていないことを確かめています。
地図そのもの（地図データ）は常に最新のものが表示されます。ライブラリの版を上げるときは次を実行します。

```
python tools/update_map_libs.py --dry-run    # 更新できる版を表示するだけ（書き換えない）
python tools/update_map_libs.py              # 大きな版（1.x など）は変えずに、その中の最新版へ
python tools/update_map_libs.py --major      # 大きな版も含めて最新版へ
```

- `modules/manual_gps_tagger.py` の版番号と `integrity` をまとめて書き換えます。
- 公開から7日たっていない版、ベータ版、npm で非推奨とされた版は選びません（`--min-age-days 0` で公開直後の版も選べます）。
- unpkg から取得したファイルが npm の配布ファイルと同じ中身であることを確かめてから、ハッシュ値を計算します。
- 更新したら、手動GPS付与ツールを起動して地図と住所検索が動くか確認してください。
  動かない場合は `git checkout -- modules/manual_gps_tagger.py` で元に戻せます。
  `--major` で大きな版を上げたときは、ライブラリの使い方が変わって地図が表示されなくなることがあります。

## バージョンと変更履歴

今のバージョンは、メニューの見出しと次のコマンドで確認できます。起動するたびにログ（`photo_organizer.log`）にも記録されます。

```
python main.py --version
```

変更の内容は [CHANGELOG.md](CHANGELOG.md) に記録します。

### バージョン番号の付け方

`1.2.3` のように「大きな変更.機能の追加.不具合の修正」の3つの数字で表します（[セマンティック バージョニング](https://semver.org/lang/ja/)）。

| 変更の種類 | 上げる数字 | 例 |
|---|---|---|
| 不具合の修正だけ | 3つ目 | 1.0.0 → 1.0.1 |
| 機能の追加・改善（今までの設定・使い方のまま動く） | 2つ目（3つ目は0に戻す） | 1.0.1 → 1.1.0 |
| `config.json` の書き方が変わるなど、今までの設定・使い方のままでは動かない変更 | 1つ目（2つ目・3つ目は0に戻す） | 1.1.0 → 2.0.0 |

### 変更を加えるとき

変更をコミットするたびに、`CHANGELOG.md` の「未リリース」に内容を書き足します。見出しは次の4つを使います。

- **追加**: 新しい機能
- **変更**: 今までの機能の動きや表示の変更
- **修正**: 不具合の修正
- **削除**: なくした機能

### 新しいバージョンを公開するとき

1. `CHANGELOG.md` の「未リリース」の見出しを、新しい番号と日付（例: `## [1.1.0] - 2026-12-01`）に書き換え、その上に空の「未リリース」を作り直す。
   ファイル末尾のリンク（`[1.1.0]: https://github.com/.../releases/tag/v1.1.0` など）も追加する。
2. `modules/__init__.py` の `__version__` と、`pyproject.toml` の `version` を新しい番号にする。
3. `pytest` を実行して、すべて通ることを確かめる（番号が3か所でそろっているかも確かめる）。
4. コミットして、バージョンのタグを付けて push する。

   ```
   git add -A
   git commit -m "v1.1.0"
   git tag v1.1.0
   git push
   git push origin v1.1.0
   ```

5. 必要なら GitHub の「Releases」で、タグ `v1.1.0` のリリースを作り、`CHANGELOG.md` のその版の内容を貼る。

---

## 開発

```
pip install -r requirements-dev.txt
pytest
```

`tests/` のテストのうち exiftool を使うものは、exiftool が見つからない環境では自動でスキップされます。

### 各モジュールを単独で実行する

`main.py` のあるフォルダで、`python -m` を付けて実行します（`python modules/xxx.py` のようにファイルを直接実行すると、実行方法の案内が出て終了します）。

```
python -m modules.frame_processor <画像ファイルまたはフォルダ> [YAMLのパス]
python -m modules.exif_exporter <対象フォルダ> [TSVファイル名] [exiftoolのパス]
python -m modules.manual_gps_tagger
```

### コードの構成

| ファイル | 内容 |
|---|---|
| `LICENSE` | ライセンス（MIT） |
| `CHANGELOG.md` | 変更履歴 |
| `modules/__init__.py` | バージョン番号（`__version__`） |
| `main.py` | メニュー・コマンドラインオプション・ステップの順番 |
| `modules/console.py` | 画面表示（見出し・まとめ・進み具合の行）。処理の関数は画面に直接表示せず、各ステップの入口がここを使って表示する |
| `modules/gpx_importer.py` | GPX取り込み（処理は `import_gpx_files()`、画面表示つきの入口は `run_gpx_import()`） |
| `modules/gps_tagger.py` | GPS位置情報の書き込み（処理は `geotag_photos()`、画面表示つきの入口は `apply_gps_tags()`） |
| `modules/manual_gps_tagger.py` | 手動GPS付与ツール（GUI） |
| `modules/photo_copier.py` | 写真整理・コピー（処理は `copy_jpegs()` / `copy_raws()` / `trash_files()`、入口は `copy_and_organize_photos()`） |
| `modules/exif_exporter.py` | EXIF抽出・書き出し |
| `modules/frame_processor.py` | フレーム付与（処理は `ImageProcessor`、入口は `run_frame_processing()`） |
| `modules/config_manager.py` / `constants.py` | 設定の読み込みと既定値 |
| `modules/exiftool_client.py` / `exif_utils.py` | exiftool の呼び出しと EXIF の値の変換 |
| `tools/update_map_libs.py` | 地図ライブラリの更新 |

---

## ライセンス

このプログラムは [MIT ライセンス](LICENSE)で公開しています。

`fonts/` フォルダのフォント（[Rubik](https://github.com/googlefonts/rubik)、[Sofia Sans](https://github.com/lettersoup/Sofia-Sans)）は、それぞれの作者が [SIL Open Font License 1.1](fonts/OFL.txt) で配布しているもので、MIT ライセンスの対象外です。
