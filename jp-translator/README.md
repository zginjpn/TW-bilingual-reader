# TW (Bilingual Reader & Word Processor)

> 対訳リーダー & ワープロ。1文ごとに原文の下へ訳文を並べます。

日本語 / 英語などの文章を **1文ごとに「原文 → 訳文」の上下2行** で並べる、デスクトップの対訳リーダー。
原文と訳文は **同じ1枚のページ** に表示され、**原文は淡い青、訳文は淡い赤** で色分け。
原文・訳文をクリックすると読み上げます（原文は日本語のまま、訳文は各言語で）。
翻訳は **内蔵 Google 翻訳（API キー不要）** または
**同梱のオフライン M2M100（ネット不要）** を使い、
**英語・中文・한국어・Français・Español・Português・Tiếng Việt の7言語** を訳文として選べます。
用語集・自分の本・図版ノート・A4 PDF / Word（.docx）出力に加えて、
**EPUB 電子書籍（図版 + 本文）の取り込み**、
**原文をひらがなに変換するボタン**、
**TW 対訳ファイル（.tw.json）の保存 / 再開（再変換なし）**、
Google 翻訳風の **言語入れ替え（⇄）・履歴・お気に入り** を備えます。

> 旧「日本語 → 8言語 リアルタイム翻訳」(ui.py) もアプリ内の
> 「リアルタイム翻訳」ボタンから開ける（こちらも内蔵 Google 翻訳を使用）。

---

## 1. 30秒で使う

```bat
cd /d D:\桌面\翻译\jp-translator
python main.py
```

または `TW.exe` をダブルクリック。

1. 1枚のページに原文を貼り付け
2. 上部で「原文」の言語（自動判定 / 日本語 / English / 中文 / 한국어 / Français / Español / Português / Tiếng Việt）と
   「訳文」の言語（7候補）を選ぶ
3. 「▶ 変換して2文2行に」を押す
4. 同じページに「原文のすぐ下に訳文」が並ぶ（原文=淡青 / 訳文=淡赤）。
   ページはウィンドウいっぱいに広がる（Word・PDF・印刷は A4 縦）
5. 原文（上の行）または訳文（下の行）をクリックすると読み上げ（もう一度クリック / 「■ 停止」で停止）
6. 「両方 / 原文 / 訳文」で表示を切替
7. 「Word」で .docx、「PDF」で PDF、「印刷」で印刷
8. 「保存」で TW 対訳ファイル（.tw.json）に保存。次回「開く」で選ぶと、
   翻訳し直さずにそのまま表示され、クリックで読み上げできます。

原文の漢字・カタカナをひらがなにしたいときは「あ ひらがな」を押します
（原文入力中は原文を置き換え、2文2行表示中は原文だけを変換して訳文は残します）。
原文を直したいときは「原文に戻る」を押します（訳文は消えます）。

**電子書籍を読むとき**は「電子書籍」を押して `.epub` を選ぶだけです。
本文が 2文2行に翻訳され、本の順番どおりに図版が差し込まれます（Word / PDF にも図版入り）。
**言語を入れ替える**ときは上部の「⇄」、**過去の変換を開く**ときは「履歴」、
**今のページを保存**するときは「保存」（.tw.json）または「★」（お気に入り）を使います。
保存済みの訳文ペアは、履歴・お気に入り・TW 対訳ファイルのどれから開いても再翻訳しません。

Google 翻訳を使う場合はインターネット接続が必要です（API キー・追加インストールは不要）。
オフライン版は同梱の M2M100 で、ネットなしでも翻訳できます。
1ページ（数十文）でおよそ 1〜3 秒。同じ文は 2 回目からキャッシュで瞬時に出ます。

---

## 2. ファイル構成

| ファイル | 役割 |
|---|---|
| `main.py` | 入口。`--smoke` で起動確認（logs/smoke_ok.txt） |
| `ui_wakuro.py` | メイン UI（A4 1ページ、変換、読み上げ、リンク、編集） |
| `theme.py` | 色・フォント・フラットボタン・セグメント・ttk テーマ |
| `a4sheet.py` | 白い紙（Tk Frame）。画面ではウィンドウいっぱい、PDF は A4 |
| `docmodel.py` | 文分割（日/中/韓/英/仏/西/葡/越）、言語判定、Document/Segment |
| `kana.py` | 原文の漢字・カタカナ → ひらがな変換（pykakasi / カタカナ fallback） |
| `project.py` | TW 対訳ファイル（.tw.json）の保存 / 読み込み（再変換なし・図版も保存） |
| `glossary.py` | 用語集。トークン保護 / 復元 / 既知の誤訳 / 品質ゲート |
| `book.py` | 「自分の本」ページ（book.json） |
| `engines.py` | 内蔵 Google 翻訳 / オフライン M2M100 / Google Cloud v2（任意） / キャッシュ / 翻訳パイプライン |
| `export_pdf.py` | A4 PDF（2文2行 + 図版 + 図版ノート） |
| `export_word.py` | Word .docx（2文2行 + 図版 / 編集・コピー可） |
| `ebook.py` | 書籍・文書の読み込み（EPUB / PDF / Word / テキスト。本文と画像を順番で取り出す） |
| `library.py` | 履歴・お気に入りの保存（library.json） |
| `notes.py` | 図版ノートのモデル（画像 + ストローク + 消しゴム + PNG） |
| `notes_ui.py` | 図版ノート UI（「図版ノート」ボタンで別ウィンドウ） |
| `tts.py` | 音声読み上げ（Windows SAPI / オンライン音声フォールバック） |
| `dialogs.py` | 設定（翻訳 / 表示・音声 / このアプリについて）/ 画像の挿入・管理 / 用語集 / 本 / 用語レポート / 履歴・お気に入り |
| `imageutil.py` | 画像の読み込み・形式変換（TIFF 複数ページ / 16bit / 透過 PNG など） |
| `dnd.py` | Windows のファイル ドラッグ＆ドロップ（WM_DROPFILES、追加ライブラリ不要） |
| `ui.py` | リアルタイム翻訳ウィンドウ（内蔵 Google 翻訳） |
| `config.py` | パス・設定・環境変数・config.local.json |
| `glossary.json` / `book.json` / `library.json` | ユーザーデータ（用語集・本・履歴） |
| `tests/` | 単体テスト + UI スモーク |

---

## 3. 翻訳エンジン

### 3.1 内蔵 Google 翻訳（既定・API キー不要）

- エンドポイント: `https://translate.googleapis.com/translate_a/single`
  （Google 翻訳の Web 版が使っているもの。API キーも課金設定も不要）
- 1 文 = 1 リクエスト。4 並列で送るので、1ページでも待たされません。
- 言語コードは `ja / en / zh-CN / ko / fr / es / pt / vi` に変換して送る。
- 用語集は **トークン保護**（`QXZTERM01QXZ`）で固有名詞を守る。
- 長文（1400 文字超）は句点で分割して送り、結果を連結する。
- 429（混雑）は自動で待って再試行（最大 3 回）。
- オフラインでは翻訳できません（その場合はエラーを表示）。

### 3.2 オフライン M2M100（オフライン版）

- モデル: `facebook/m2m100_418M` を CTranslate2 で int8 変換（MIT）。
- モデル置き場: `models/m2m100-418m-int8/`（`model.bin` + SentencePiece + vocab）。
- ネットワーク接続は一切使わない。文章は外部送信されない。
- 日本語・英語・中国語・韓国語・フランス語・スペイン語・ポルトガル語・ベトナム語に対応。
- 用語集トークン保護にも対応。
- 品質は Google より低く、初回はモデル読み込みに数秒かかる。

### 3.3 Google Cloud Translation v2（任意）

環境変数 `GOOGLE_TRANSLATE_API_KEY` を設定した場合だけ、こちらを使います。
API キー・課金・Translation API の有効化が必要です。通常は不要です。

### 3.4 エンジンの選択

- `auto`（既定）: 起動時にネット接続を確認。オンラインなら Google、オフラインなら M2M100。
- `google`: 内蔵 Google 翻訳。`GOOGLE_TRANSLATE_API_KEY` があれば Google Cloud Translation。
- `offline`: M2M100。モデルが無い軽量版では選べません。
- 設定画面の「接続 / 翻訳テスト」で疎通確認できます。
- 設定は `config.local.json` の `engine_mode` に保存されます。

### 3.5 Google 翻訳風の機能

| 機能 | 場所 | 動作 |
|---|---|---|
| 言語の入れ替え | 上部の「⇄」 | 原文と訳文の言語を交換（「変換」で再翻訳） |
| 履歴 | 上部「履歴」→ 履歴タブ | 過去の原文・方向を一覧。選んで「復元」で再翻訳 |
| お気に入り | ツールバー「★」/「履歴」→ お気に入り | 今の 2文2行ページを保存・削除。復元は即表示 |
| 読み上げ | 原文 / 訳文クリック | 原文は日本語のまま、訳文は各言語で |
| コピー | ツールバー「コピー」 | 表示中の内容をクリップボードへ |

履歴とお気に入りは `library.json` に保存されます（履歴 50 件 / お気に入り 100 件まで）。
電子書籍のお気に入りは本文のみ（図版は保存されません）。

---

## 4. 2文2行の組み立て

```
原文テキスト
  ↓ docmodel.split_sentences()
Segment[]  (sid, text, para)
  ↓ engines.translate_document()
各 Segment に translation
  ↓ Document.pair_dicts()
[{source, target, source_lang, target_lang, para}]
  ↓ ui_wakuro._render() / export_pdf.build_pdf()
画面 / Word / PDF
```

- 日本語・中国語は `。！？`、英語・韓国語・仏語・西語・葡語・越語は `.!?` で分割。
  英語の `Mr.` / `U.S.` / `e.g.` は切らない。
- 空行は段落として保持。単なる改行は文の区切り。
- 表示順は **原文が上、訳文が下**（例: 日本語→中文、English→한국어）。
- 原文行は淡い青、訳文行は淡い赤。Word / PDF でも同じ色分け。
- 長い文は A4 幅で折り返すが、訳文は必ずその原文の直下。
- 原文入力と 2文2行表示は **同じ1ページ**。画面ではウィンドウいっぱいに広げ、
  Word・PDF・印刷は A4 縦。左右2ペインには分けない。

---

## 4.5 電子書籍（EPUB / PDF / Word / テキスト）

「電子書籍」ボタンで本を開くと、本文を 2文2行に翻訳し、
**本に載っている順番のまま図版を差し込んで** 表示します。

- 対応形式: **EPUB**（リフロー型）、**PDF**（文字が埋め込まれている本）、**Word（.docx、本文 + インライン画像）**、
  **テキスト**（.txt / .md / .html）。
- PDF はページ内の文字ブロックと画像を上から順に取り出します。
  段組みの本は読み順が前後することがあります。
- スキャンした PDF（画像だけの本）は文字が無いため翻訳できません（OCR 未対応）。
- MOBI / AZW3（Kindle）、旧 .doc は未対応。Calibre で EPUB に変換するか、Word で .docx 保存。
- 本文は段落ごとに文へ分割 → 1文 = 原文行 + 訳文行。見出しも 1 行として扱う。
- 図版は画面幅に合わせて拡大縮小し、中央に配置。キャプション（alt）も表示。
- 「Word」で **図版入りの .docx**、「PDF」で **図版入りの A4 PDF** を出力できます。
- 編集モードで訳文を直せます（図版はそのまま残ります）。
- 図版の中の文字（写真・スキャン）は翻訳しません（OCR は未対応）。

### 4.5.1 画像を本文データに挿入（Word と同じ操作）

2文2行のページで **画像を入れたい場所をクリック** すると、その位置に
縦線のカーソル（挿入位置）と薄い色の帯が表示されます。そのあと、

- ツールバーの **「画像 ▾」→「画像を挿入...」** でファイルを選ぶ
- **Ctrl+V** で、コピーした画像（スクリーンショット・Web の画像など）を貼り付ける
- 右クリック → **「ここに画像を挿入...」/「ここに画像を貼り付ける」**
- 画像ファイルを **エクスプローラーから画面へドラッグ＆ドロップ**

のどれでも、クリックした位置に画像が入ります。

- 対応形式: **PNG / JPEG / TIFF（複数ページは全ページ）/ WEBP / BMP / GIF / ICO / TGA** など
  Pillow が読める画像。TIFF は読み込み時に PNG へ変換して保存します。
- 挿入位置は「先頭 / 文1の後 / … / 末尾」から選ぶこともできます。
- 挿入した画像は画面・PDF・Word に本文と同じ順番で出力されます。
- **TW 対訳ファイル（.tw.json）にも base64 で保存**され、次回「開く」で復元されます。
- **削除**: 画像を右クリック →「この画像を削除」、画像を選んで Delete キー、
  または「画像 ▾」→「挿入した画像を管理...」から削除できます。
- **移動**: 画像をドラッグして別の位置へ移動できます。右クリック →
  「この画像の位置を変更...」でも移動できます。
- 電子書籍の図版とユーザー挿入画像は同じ表示単位で順番に並びます。
  電子書籍の図版そのものは元ファイル由来のため削除できません。
- 未変換（原文入力中）に追加した画像は、変換後に本文の先頭へ入ります。
- 本文の通常クリックは読み上げも行います。読み上げずに位置だけ決めたいときは、
  右クリック →「ここに画像を挿入...」/「ここに画像を貼り付ける」を使います。

---

## 4.6 原文を PDF / Word から取り込む

「開く」ボタンはテキストだけでなく、**PDF（文字入り）** と **Word（.docx）** の
本文を原文欄へ取り込めます（`read_source_file()`）。

- PDF: PyMuPDF で文字ブロックを取り出して改行で連結。スキャン PDF は OCR 未対応。
- Word: 段落と表を読みます。Word 内の画像は「開く」の原文取り込みでは使いませんが、
  「電子書籍」ボタンから開くと本文 + インライン画像を順番どおりに取り込みます。
- 旧 .doc は未対応。Word で .docx として保存してください。
- 取り込んだあとは通常どおり「変換」で 2文2行にできます。

---

## 5. 用語集（Rust Belt 対策）

`glossary.json`:

```json
{
  "entries": [
    {
      "source": "ラストベルト",
      "target": "Rust Belt",
      "direction": "ja-en",
      "case_sensitive": false,
      "wrong": ["Last Belt", "last belt"],
      "note": "米国中西部の製造業衰退地域。"
    }
  ]
}
```

- `direction`: `ja-en` / `en-ja` / `both`
- `wrong`: 既知の誤訳。翻訳後に target へ置換。
- `Glossary.prepare()`: 原語をトークン（`QXZTERM01QXZ`）に置換して翻訳後に戻す
- 翻訳後 `Glossary.verify()` で「原文に用語があるのに訳文に無い」を検出。
  UI の「用語チェック」に表示。

---

## 6. 自分の本（book.json）

```json
{
  "title": "私の本",
  "pages": [
    {
      "id": "semicircle",
      "title": "半円",
      "keywords": ["半円", "semicircle", "half circle"],
      "body": "円を直径で2つに分けたときの、それぞれの形。",
      "related": ["circle", "diameter"]
    }
  ]
}
```

- 原文のキーワードに下線 → クリックでページを開く。訳文の下線語は Ctrl+クリック。
- ページが無い語は Google 検索へ。
- `本を読み込む (JSON)` で差し替え。

---

## 7. 図版ノート

「図版ノート」ボタンで別ウィンドウに開きます（メインの1ページを塞ぎません）。

- 画像 (PNG/JPG/WEBP/BMP) を A4 に自動フィット。
- 赤ペン / 青ペン / 消しゴム（ストローク単位で消す）/ 太さ / 元に戻す / 全消去。
- 座標は A4 論理座標 (794×1123) で保持。画面・PNG・PDF で同じ位置。
- PDF に含める場合、最終ページに A4 比率で描画。

---

## 7.5 音声読み上げ（原文・訳文クリック）

- 2文2行の **原文（上の行）をクリック** すると、日本語のまま読み上げます。
- **訳文（下の行）をクリック** すると、その言語で読み上げます。
  下線付きの用語の上でも、まず読み上げます。
- 原文行の下線語（用語・本）は通常クリックで開きます（読み上げない）。
  訳文行の下線語を開くときは **Ctrl+クリック**。
- 再生中にもう一度同じ訳文をクリックするか、右下の「■ 停止」で止まります。
- 編集モード中は通常クリックでカーソル移動。Ctrl+クリックで読み上げ / リンクを開きます。
- 読み上げの優先順位:
  1. Windows にその言語の音声 (SAPI) があれば **オフライン** で読み上げ。
  2. 無い場合だけ **オンライン音声（Google）** にフォールバック。
- 「設定」→「音声読み上げ (TTS)」で ON/OFF、オンライン許可、速度 (-10〜10) を変更できます。
- 日本語音声が入っていない Windows では、オンライン許可をONにしてください。
  完全オフラインにしたい場合はオンラインをOFFにし、Windows の音声パックを追加します。

## 8. Word / PDF / 印刷

### Word (.docx)

- `python-docx` で A4 縦の .docx を生成（`export_word.py`）。
- 原文=淡い青 / 訳文=淡い赤。Word 上でそのまま編集・コピー・印刷できる。
- 表示モード (`both` / `src` / `tgt`) を反映。図版も本文順に挿入。
- ヘッダー（タイトル・日付）、フッター（ページ番号）。
- 図版ノートは Word には含めない（PDF のみ）。

### PDF / 印刷

- A4 縦。18mm マージン。ヘッダー（タイトル・日付）、フッター（モード・ページ番号）。
- 日本語フォント: `C:\Windows\Fonts\msgothic.ttc` → `YuGothM.ttc` → `meiryo.ttc` の順。
  見つからなければ `HeiseiKakuGo-W5` (CID)。
- 表示モード (`both` / `src` / `tgt`、旧 `ja` / `en` も互換) をそのまま反映。
- 原文は淡い青、訳文は淡い赤の帯で出力。
- テキストベースなのでコピー可能。Adobe Acrobat は不要（既定の PDF アプリで開く）。
- スキャン PDF は画像なのでコピー不可（OCR 未対応）。
- 「印刷」は一時 PDF を作り、Windows の既定 PDF アプリに `print` を依頼。

---

## 9. 設定

設定画面は **「翻訳」「表示・音声」「このアプリについて」** の 3 タブです。
「このアプリについて」に開発元と連絡先を表示します。

| 項目 | 内容 |
|---|---|
| 会社名 / ホームページ | LCC株式会社 — https://www.lcc-japan.co.jp/ |
| 社長メールアドレス | toshi10@lcc-japan.co.jp |
| 開発担当メールアドレス | zhu@lcc-japan.co.jp |

会社名・URL・メールアドレスはクリックで開けます。メールアドレスは「コピー」ボタンでもコピーできます。

`config.local.json`（初回は無し。UI の「設定」で作成）:

```json
{
  "engine_mode": "auto",
  "font_size": 16,
  "jp_font": "Yu Gothic",
  "en_font": "Georgia",
  "use_cache": 1,
  "pdf_include_notes": 1,
  "tts_enabled": 1,
  "tts_online": 1,
  "tts_rate": 0
}
```

環境変数が優先:

| 変数 | 既定 | 説明 |
|---|---|---|
| `JP_ENGINE_MODE` | `auto` | `auto` / `google` / `offline` |
| `JP_OFFLINE_MODEL_DIR` | `models/m2m100-418m-int8` | オフラインモデルのフォルダ |
| `JP_OFFLINE_BEAM_SIZE` | `4` | オフライン翻訳の beam size |
| `GOOGLE_TRANSLATE_API_KEY` | — | 設定すると Google Cloud Translation を使用 |
| `GOOGLE_WEB_ENDPOINT` | Google の URL | 内蔵翻訳の接続先（通常は変更不要） |
| `JP_TRANSLATOR_WEB_WORKERS` | `4` | 同時リクエスト数 |
| `JP_TRANSLATOR_FONT_SIZE` | `16` | 画面/PDF の基準 pt |
| `JP_TRANSLATOR_JP_FONT` | `Yu Gothic` | 日本語フォント |
| `JP_TRANSLATOR_EN_FONT` | `Georgia` | 英語フォント |
| `JP_TRANSLATOR_CACHE` | `1` | 翻訳キャッシュ |
| `JP_TRANSLATOR_PDF_NOTES` | `1` | 図版ノートを PDF に含める |
| `JP_TTS_ENABLED` | `1` | 原文・訳文クリックの読み上げ |
| `JP_TTS_ONLINE` | `1` | 音声が無い場合のオンライン音声を許可 |
| `JP_TTS_RATE` | `0` | SAPI の読み上げ速度 (-10〜10) |

旧ローカル LLM は v3.0 で削除しました。v3.2 では軽量なオフライン翻訳（M2M100 + CTranslate2）を追加しています。

---

## 10. テスト

```bat
python -m unittest tests.test_docmodel tests.test_glossary tests.test_engines ^
      tests.test_export_notes tests.test_book tests.test_ui_smoke tests.test_tts ^
      tests.test_ebook tests.test_library tests.test_offline tests.test_word ^
      tests.test_kana tests.test_project -v

:: 起動確認（UI + PDF）
python main.py --smoke
cat logs\smoke_ok.txt

:: 翻訳エンジンの疎通確認（実際に1文翻訳）
python main.py --engine-smoke
cat logs\engine_smoke.txt

:: オフライン M2M100 の疎通確認（モデル同梱時）
python main.py --offline-smoke
cat logs\offline_smoke.txt

:: 電子書籍（EPUB 読み込み + 図版入り PDF）の疎通確認
python main.py --ebook-smoke
cat logs\ebook_smoke.txt

:: Word (.docx) 出力の疎通確認
python main.py --word-smoke
cat logs\word_smoke.txt

:: ひらがな変換の疎通確認
python main.py --kana-smoke
cat logs\kana_smoke.txt

:: TW 対訳ファイル（保存→再開）とひらがなの疎通確認
python main.py --project-smoke
cat logs\project_smoke.txt

:: 音声読み上げの起動確認（実際に短い音声を再生）
python main.py --tts-smoke
cat logs\tts_smoke.txt
```

新テストは 90 件（オフライン 7 件 / Word 6 件 / ひらがな 5 件 / TW 対訳ファイル 6 件を含む）。
Google Cloud は `httpx.MockTransport` でモック。
UI スモークはスタブエンジンで「1ページ・原文の下に訳文・原文/訳文クリックで読み上げ・
モード切替・編集・PDF・電子書籍（図版入り）・履歴/お気に入り・ひらがな変換・
保存した TW 対訳ファイルの再変換なし再開」を確認。
EPUB パーサと履歴保存は単体テストで確認。

---

## 11. exe ビルド

```bat
python -m PyInstaller --noconfirm --distpath dist --workpath build TW.spec
copy /Y "dist\TW.exe" .
"TW.exe" --smoke
"TW.exe" --engine-smoke
"TW.exe" --offline-smoke
"TW.exe" --ebook-smoke
"TW.exe" --word-smoke
"TW.exe" --tts-smoke
"TW.exe" --kana-smoke
"TW.exe" --project-smoke
type logs\smoke_ok.txt
type logs\tts_smoke.txt
```

依存: `httpx`, `reportlab`, `Pillow`, `ctranslate2`, `sentencepiece`, `python-docx`, `pykakasi`。Python 3.12 推奨（PyInstaller 6.20）。
軽量版は exe 単体で動きます。オフライン版は exe と同じ場所に
`models/m2m100-418m-int8/` を置いてください（約500MB）。
PyInstaller は ctranslate2 の DLL を `collect_dynamic_libs`、pykakasi の読み辞書を `collect_data_files` で同梱します（`TW.spec`）。

---

## 12. 既知の制限

- Google 翻訳にはインターネット接続が必要。オフライン版の M2M100 はネット不要。
- オフライン M2M100 は Google より翻訳品質が低く、初回にモデル読み込みの待ち時間がある。
- 電子書籍は EPUB / PDF（文字入り）/ Word（.docx、本文 + インライン画像）/ テキスト。
  スキャン本、図版内の文字（OCR）、DRM 付き EPUB、MOBI / AZW3、旧 .doc は未対応。
- 図版ノートは 1 ページのみ。Word 出力には含まれない（PDF のみ）。
- 「自分の本」のページ編集 UI は無い（JSON 手書き）。
- 音声読み上げは実装済み。日本語音声が無い PC ではオンライン音声を使います。
  音声認識（発音チェック）は未実装（次の段階）。
- Google 翻訳を使うと原文は Google に送信される（社外秘の文章では注意）。
  オフライン M2M100 は PC 内だけで処理し、外部送信しない。

---

## 13. 権威副本

- ソース: `D:\桌面\翻译\jp-translator\`
- 交付版 (v3.7 オフライン): `D:\桌面\翻译\TW_v3.7_オフライン版\` / `TW_v3.7_オフライン版.zip`
- 交付版 (v3.7 軽量): `D:\桌面\翻译\TW_v3.7_軽量版\` / `TW_v3.7_軽量版.zip`
- デモ素材: `D:\桌面\翻译\TW_デモ.zip`
- 旧ビルド手順/履歴: `..\构建总结.md`
