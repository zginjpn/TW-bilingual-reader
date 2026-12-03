"""配置：翻訳エンジン、语言表、表示/音声の既定値。

翻訳は **内蔵 Google 翻訳（API キー不要）** を既定にし、
**オフライン M2M100** が同梱されていればネットなしでも翻訳できる。
"""

import json
import os
import sys

# 应用根目录：打包成 exe 后取 exe 所在目录（glossary.json 等与 exe 同级），
# 直接跑源码时取本文件所在目录。
if getattr(sys, "frozen", False):
    APP_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------- 新形态（TW）
APP_NAME = "TW"
APP_VERSION = "3.7"

# 開発元・お問い合わせ先（設定画面「このアプリについて」に表示）
COMPANY_NAME = "LCC株式会社"
COMPANY_URL = "https://www.lcc-japan.co.jp/"
PRESIDENT_EMAIL = "toshi10@lcc-japan.co.jp"
DEVELOPER_EMAIL = "zhu@lcc-japan.co.jp"
GLOSSARY_PATH = os.path.join(APP_DIR, "glossary.json")
BOOK_PATH = os.path.join(APP_DIR, "book.json")
LIBRARY_PATH = os.path.join(APP_DIR, "library.json")
CACHE_DIR = os.path.join(APP_DIR, "cache")
LOCAL_CONFIG_PATH = os.path.join(APP_DIR, "config.local.json")

# 内蔵 Google 翻訳（Web エンドポイント / API キー不要）
GOOGLE_WEB_ENDPOINT = os.getenv(
    "GOOGLE_WEB_ENDPOINT",
    "https://translate.googleapis.com/translate_a/single",
)
# 同時リクエスト数。増やすと速いが、Google 側にブロックされやすい。
GOOGLE_WEB_WORKERS = int(os.getenv("JP_TRANSLATOR_WEB_WORKERS", "4"))

# Google Cloud Translation v2（任意・API キーがある場合のみ）
GOOGLE_TRANSLATE_ENDPOINT = os.getenv(
    "GOOGLE_TRANSLATE_ENDPOINT",
    "https://translation.googleapis.com/language/translate/v2",
)
TRANSLATION_CHUNK = int(os.getenv("JP_TRANSLATOR_CHUNK", "50"))
CACHE_LIMIT = int(os.getenv("JP_TRANSLATOR_CACHE_LIMIT", "5000"))

# オフライン翻訳（M2M100 / CTranslate2）。models フォルダは exe と同じ場所。
OFFLINE_MODEL_DIR = os.path.join(APP_DIR, "models", "m2m100-418m-int8")
OFFLINE_BEAM_SIZE = int(os.getenv("JP_OFFLINE_BEAM_SIZE", "4"))
OFFLINE_MAX_BATCH = int(os.getenv("JP_OFFLINE_MAX_BATCH", "16"))


def load_local_config():
    """读取 config.local.json（用户设置）。文件不存在/损坏时返回 {}。"""
    try:
        with open(LOCAL_CONFIG_PATH, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_local_config(updates):
    """合并写入用户设置（原子写，避免半截文件）。"""
    data = load_local_config()
    data.update(updates or {})
    tmp = LOCAL_CONFIG_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, LOCAL_CONFIG_PATH)
    return data


def get_setting(key, env_name=None, default=None):
    """设置查找顺序：环境变量 > config.local.json > 默认值。"""
    if env_name:
        value = os.getenv(env_name)
        if value not in (None, ""):
            return value
    value = load_local_config().get(key)
    return default if value in (None, "") else value


def google_api_key():
    """Google Cloud Translation の API キー（任意）。

    未設定なら内蔵 Google 翻訳（API キー不要）を使う。
    """
    return str(os.getenv("GOOGLE_TRANSLATE_API_KEY", "") or "")


def engine_mode():
    """翻訳エンジン: auto / google / offline。"""
    mode = str(get_setting("engine_mode", "JP_ENGINE_MODE", "auto")).strip().lower()
    return mode if mode in ("auto", "google", "offline") else "auto"


def offline_model_dir():
    return str(get_setting("offline_model_dir", "JP_OFFLINE_MODEL_DIR", OFFLINE_MODEL_DIR))


def offline_model_available():
    """オフライン模型（model.bin + tokenizer）が揃っているか。"""
    folder = offline_model_dir()
    required = ("model.bin", "sentencepiece.bpe.model", "vocab.json",
                "special_tokens_map.json")
    return all(os.path.isfile(os.path.join(folder, name)) for name in required)


def offline_lang(code):
    """M2M100 用の言語コード（zh-CN → zh など）。"""
    code = str(code or "").strip().lower()
    if code.startswith("zh"):
        return "zh"
    if code.startswith("ja"):
        return "ja"
    if code.startswith("ko"):
        return "ko"
    if code.startswith("fr"):
        return "fr"
    if code.startswith("es"):
        return "es"
    if code.startswith("pt"):
        return "pt"
    if code.startswith("vi"):
        return "vi"
    return "en"


def ui_font_size():
    try:
        return max(10, min(28, int(get_setting("font_size", "JP_TRANSLATOR_FONT_SIZE", 16))))
    except (TypeError, ValueError):
        return 16


def ui_jp_font():
    return str(get_setting("jp_font", "JP_TRANSLATOR_JP_FONT", "Yu Gothic"))


def ui_en_font():
    return str(get_setting("en_font", "JP_TRANSLATOR_EN_FONT", "Georgia"))


def use_cache():
    return str(get_setting("use_cache", "JP_TRANSLATOR_CACHE", "1")).lower() not in ("0", "false", "no")


def tts_enabled():
    """原文・訳文クリックの読み上げを有効にする。"""
    return str(get_setting("tts_enabled", "JP_TTS_ENABLED", "1")).lower() not in ("0", "false", "no")


def tts_online():
    """PC に目的言語の音声が無いとき、オンライン音声を使ってよいか。"""
    return str(get_setting("tts_online", "JP_TTS_ONLINE", "1")).lower() not in ("0", "false", "no")


def tts_rate():
    """SAPI の読み上げ速度 (-10〜10)。"""
    try:
        return max(-10, min(10, int(get_setting("tts_rate", "JP_TTS_RATE", 0))))
    except (TypeError, ValueError):
        return 0


def pdf_include_notes():
    return str(get_setting("pdf_include_notes", "JP_TRANSLATOR_PDF_NOTES", "1")).lower() not in ("0", "false", "no")

# ---------------------------------------------------------------- 语言
SOURCE_LANG = "日本語"

# 键 = 语言代码（内部稳定标识）；label = 界面按钮文字（日语）；name = 提示词里用的语言名（日语）
LANGUAGES = {
    "zh": {"label": "中国語", "name": "中国語（簡体字）", "code": "zh-Hans"},
    "en": {"label": "英語", "name": "英語", "code": "en"},
    "ko": {"label": "韓国語", "name": "韓国語", "code": "ko"},
    "fr": {"label": "フランス語", "name": "フランス語", "code": "fr"},
    "de": {"label": "ドイツ語", "name": "ドイツ語", "code": "de"},
    "es": {"label": "スペイン語", "name": "スペイン語", "code": "es"},
    "pt": {"label": "ポルトガル語", "name": "ポルトガル語", "code": "pt"},
    "vi": {"label": "ベトナム語", "name": "ベトナム語", "code": "vi"},
    "th": {"label": "タイ語", "name": "タイ語", "code": "th"},
}
DEFAULT_LANG = os.getenv("JP_TRANSLATOR_TARGET", "zh")
if DEFAULT_LANG not in LANGUAGES:
    DEFAULT_LANG = "zh"

# ---------------------------------------------------------------- 2文2行ワープロの言語
# UI に出す 8 言語。原文を除いた 7 言語を「訳文」候補として表示する。
WAKURO_LANGUAGES = {
    "ja": {"label": "日本語", "name": "日本語", "google": "ja", "tts": "ja"},
    "en": {"label": "English", "name": "英語", "google": "en", "tts": "en"},
    "zh": {"label": "中文", "name": "中国語（簡体字）", "google": "zh-CN", "tts": "zh-CN"},
    "ko": {"label": "한국어", "name": "韓国語", "google": "ko", "tts": "ko"},
    "fr": {"label": "Français", "name": "フランス語", "google": "fr", "tts": "fr"},
    "es": {"label": "Español", "name": "スペイン語", "google": "es", "tts": "es"},
    "pt": {"label": "Português", "name": "ポルトガル語", "google": "pt", "tts": "pt"},
    "vi": {"label": "Tiếng Việt", "name": "ベトナム語", "google": "vi", "tts": "vi"},
}
WAKURO_LANG_ORDER = ["ja", "en", "zh", "ko", "fr", "es", "pt", "vi"]
WAKURO_DEFAULT_TARGET = {
    "ja": "en", "en": "ja", "zh": "en", "ko": "en",
    "fr": "en", "es": "en", "pt": "en", "vi": "en",
}


def lang_meta(key: str):
    return WAKURO_LANGUAGES.get(key, WAKURO_LANGUAGES["en"])


def lang_label(key: str) -> str:
    return lang_meta(key)["label"]


def lang_name(key: str) -> str:
    return lang_meta(key)["name"]


def lang_google(key: str) -> str:
    return lang_meta(key)["google"]


def lang_tts(key: str) -> str:
    return lang_meta(key)["tts"]


def default_target(source: str) -> str:
    target = WAKURO_DEFAULT_TARGET.get(source, "en")
    if target == source:
        target = "en" if source != "en" else "ja"
    return target


def target_languages(source: str):
    """原文を除いた訳文候補（原文以外のすべての言語）。"""
    return [k for k in WAKURO_LANG_ORDER if k != source]

DEBOUNCE_MS = int(os.getenv("JP_TRANSLATOR_DEBOUNCE_MS", "700"))

# ---------------------------------------------------------------- 2文2行ワープロ
# A4 の画面表示（96dpi 相当の論理座標）
A4_W = 794.0
A4_H = 1123.0
PDF_MARGIN_MM = 18
# PDF / 画面の基準フォントサイズ。A4 縦・16pt は「大きめの教科書」設定。
PDF_FONT_SIZE = ui_font_size()

