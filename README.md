# TW — 対訳リーダー & ワープロ / Bilingual Reader & Word Processor

日本語 / English / 中文 / 한국어 / Français / Español / Português / Tiếng Việt

> 文章を 1 文ごとに **「原文 → 訳文」の上下 2 行** で並べて表示する、Windows 用デスクトップ対訳リーダー & ワープロ。
> A Windows desktop bilingual reader / word processor that lays out every sentence as **two lines: source on top, translation below**.

![画面例](jp-translator/画面例.png)

---

## 主な機能 / Features

| 機能 | 説明 |
| --- | --- |
| **2 文 2 行表示** | 原文を淡い青、訳文を淡い赤で色分けし、同じ 1 枚のページに並べる |
| **翻訳エンジン 2 系統** | 内蔵 Google 翻訳（API キー不要） / 同梱のオフライン **M2M100**（ネット不要） |
| **7 言語** | 英語・中文・한국어・Français・Español・Português・Tiếng Việt（原文は自動判定 + 8 言語） |
| **EPUB 電子書籍** | 本文を 2 文 2 行に翻訳し、図版を本の順番どおりに差し込む |
| **読み上げ (TTS)** | 原文行・訳文行をクリックすると読み上げ（原文は日本語のまま、訳文は各言語で） |
| **書き出し** | A4 縦の **PDF** / **Word (.docx)** / 印刷 |
| **ひらがな変換** | 原文の漢字・カタカナをひらがなに変換 |
| **TW 対訳ファイル** | `.tw.json` で保存 / 再開（再翻訳なし・瞬時に復元） |
| **用語集・自分の本・図版ノート** | ユーザー辞書、書籍ライブラリ、図版メモ |
| **Google 翻訳風 UI** | 言語入れ替え（⇄）・履歴・お気に入り |

---

## すぐに使う / Quick Start

### 1. 配布版（Python 不要）

[Releases](https://github.com/zginjpn/TW-bilingual-reader/releases/latest) から ZIP をダウンロードして展開し、`TW.exe` をダブルクリックします。

| ファイル | 内容 | サイズ |
| --- | --- | --- |
| [`TW_v3.7_light.zip`](https://github.com/zginjpn/TW-bilingual-reader/releases/download/v3.7/TW_v3.7_light.zip) | **軽量版**：アプリ本体のみ（Google 翻訳を使用。ネット接続が必要） | 81 MB |
| [`TW_v3.7_offline.zip`](https://github.com/zginjpn/TW-bilingual-reader/releases/download/v3.7/TW_v3.7_offline.zip) | **オフライン版**：上記 + オフライン M2M100 モデル同梱（ネット不要） | 521 MB |
| [`TW_demo.zip`](https://github.com/zginjpn/TW-bilingual-reader/releases/download/v3.7/TW_demo.zip) | 動作確認用デモ（サンプル EPUB・出力例・画面キャプチャ） | 87 MB |
| [`m2m100-418m-int8.zip`](https://github.com/zginjpn/TW-bilingual-reader/releases/download/v3.7/m2m100-418m-int8.zip) | オフライン翻訳モデルのみ（ソースから実行する人向け） | 477 MB |
| [`TW_intro_slides_ja_1080p.mp4`](https://github.com/zginjpn/TW-bilingual-reader/releases/download/v3.7/TW_intro_slides_ja_1080p.mp4) | 紹介動画（2 分 / 1080p） | 77 MB |

過去のバージョンは [v3.6](https://github.com/zginjpn/TW-bilingual-reader/releases/tag/v3.6) / [v3.5](https://github.com/zginjpn/TW-bilingual-reader/releases/tag/v3.5) から取得できます。

### 2. ソースから実行

```bash
git clone https://github.com/zginjpn/TW-bilingual-reader.git
cd TW-bilingual-reader/jp-translator
python -m venv venv
venv\Scripts\pip install -r requirements.txt
venv\Scripts\python main.py
```

> オフライン翻訳を使う場合は [`m2m100-418m-int8.zip`](https://github.com/zginjpn/TW-bilingual-reader/releases/download/v3.7/m2m100-418m-int8.zip)（477 MB）をダウンロードし、`jp-translator/models/` に展開してください。
> リポジトリには容量の都合でモデル本体・ビルド生成物・exe は含めていません（配布版はすべて Releases にあります）。

---

## リポジトリ構成 / Repository Layout

```
.
├── jp-translator/            アプリ本体（Python + PySide6）
│   ├── main.py               エントリポイント
│   ├── ui_wakuro.py          メイン画面（2 文 2 行エディタ）
│   ├── ui.py                 旧「リアルタイム翻訳」画面
│   ├── dialogs.py            履歴・設定・図版ノートなどのダイアログ
│   ├── engines.py            翻訳エンジン（Google / オフライン M2M100）
│   ├── ebook.py              EPUB 取り込み
│   ├── export_pdf.py         PDF 書き出し
│   ├── export_word.py        Word (.docx) 書き出し
│   ├── tts.py                読み上げ
│   ├── kana.py               ひらがな変換
│   ├── docmodel.py           文分割・対訳ペアのモデル
│   ├── project.py            .tw.json 保存 / 再開
│   ├── tests/                テスト・ベンチマーク
│   ├── README.md             詳細マニュアル（日本語）
│   ├── マニュアル.html        詳細マニュアル（HTML）
│   └── 使用手順.txt           クイックガイド
├── demo/                     デモ素材（サンプル EPUB・出力例・画面キャプチャ）
├── 视频制作/                 YouTube 紹介動画の制作資料・スクリプト
├── 参考资料/                 初期資料
├── 进度_v3.x_交接.md          バージョンごとの引き継ぎメモ
├── 构建总结.md                ビルド総括
└── 明天交付_检查清单.md        納品チェックリスト
```

---

## 動作環境 / Requirements

- Windows 10 / 11 (64bit)
- Google 翻訳を使う場合のみインターネット接続
- 配布版（`TW.exe`）は Python 不要 / ソースから動かす場合は Python 3.10+

主な依存: `PySide6`, `requests`, `python-docx`, `reportlab`, `ebooklib`, `beautifulsoup4`, `Pillow`, `pyttsx3`, `transformers`, `torch`（詳細は [`jp-translator/requirements.txt`](jp-translator/requirements.txt)）

---

## ドキュメント / Documentation

- [詳細マニュアル（日本語 / Markdown）](jp-translator/README.md)
- [詳細マニュアル（HTML）](jp-translator/マニュアル.html)
- [クイックガイド](jp-translator/使用手順.txt)
- [はじめにお読みください](はじめにお読みください.txt)

---

## ライセンス / License

本リポジトリの権利は作者に帰属します。
同梱・参照している外部モデル（M2M100）は各配布元のライセンス（MIT）に従います。
