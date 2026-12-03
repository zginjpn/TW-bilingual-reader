"""翻訳エンジンとパイプライン。

- GoogleWebTranslator : 内蔵 Google 翻訳（Web エンドポイント / API キー不要）— 既定
- GoogleV2Translator  : Google Cloud Translation v2（任意・API キー方式）
- translate_document  : 用語集トークン保護 → 翻訳 → 復元 → 品質ゲート

UI はこのモジュールだけに依存する（Tk 非依存でテスト可能）。
"""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence

import httpx

import config
from glossary import Entry, Glossary, Protected

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)
_SENTENCE_SPLIT = re.compile(r"(?<=[。．！？!?;；\n])")


def http_get(endpoint: str, params: dict, timeout: float = 20.0) -> str:
    """GET して本文を返す。

    httpx 経由だと Google 側が 429 を返すため、標準ライブラリで取得する。
    """
    url = endpoint + ("&" if "?" in endpoint else "?") + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


class EngineError(RuntimeError):
    """翻訳エンジンのエラー（UI にそのまま出せる日本語メッセージ）。"""


class Cancelled(RuntimeError):
    """ユーザーによる中止。"""


def split_for_request(text: str, limit: int = 1400):
    """1 リクエストに収まる長さへ分割する（句点優先）。"""
    text = (text or "").strip()
    if len(text) <= limit:
        return [text] if text else []
    parts: List[str] = []
    buf = ""
    for piece in _SENTENCE_SPLIT.split(text):
        if not piece:
            continue
        while len(piece) > limit:
            if buf:
                parts.append(buf)
                buf = ""
            parts.append(piece[:limit])
            piece = piece[limit:]
        if buf and len(buf) + len(piece) > limit:
            parts.append(buf)
            buf = piece
        else:
            buf += piece
    if buf:
        parts.append(buf)
    return [p for p in parts if p.strip()]


# ============================================================================
# 内蔵 Google 翻訳（API キー不要）
# ============================================================================
class GoogleWebTranslator:
    """Google 翻訳の Web エンドポイントを直接使う（追加設定なしで動く）。

    1 文 = 1 リクエスト。並列化して待ち時間を縮める。
    長文は文単位に分割して送り、結果を連結する。
    """

    id = "google-web"
    supports_context = False
    use_glossary_tokens = True
    label = "内蔵 Google 翻訳"

    MAX_CHARS = 1400

    def __init__(self, endpoint: Optional[str] = None, timeout: float = 20.0,
                 workers: Optional[int] = None, fetch=None):
        self.endpoint = endpoint or config.GOOGLE_WEB_ENDPOINT
        self.timeout = timeout
        self.workers = max(1, int(workers or config.GOOGLE_WEB_WORKERS))
        self._fetch = fetch or http_get

    def ensure_ready(self) -> None:
        # キーもローカルサービスも不要。ネットワークは送信時に判定する。
        return None

    def translate_batch(self, texts: Sequence[str], direction: str,
                        contexts: Optional[Sequence[str]] = None,
                        hints: Optional[Sequence[str]] = None) -> List[str]:
        src_key, tgt_key = direction.split("-", 1)
        src = config.lang_google(src_key)
        tgt = config.lang_google(tgt_key)
        items = list(texts)
        if not items:
            return []
        workers = max(1, min(self.workers, len(items)))
        if workers == 1:
            return [self._translate_one(t, src, tgt) for t in items]
        with ThreadPoolExecutor(max_workers=workers) as pool:
            return list(pool.map(lambda t: self._translate_one(t, src, tgt), items))

    def _translate_one(self, text: str, src: str, tgt: str) -> str:
        text = (text or "").strip()
        if not text:
            return ""
        parts = split_for_request(text, self.MAX_CHARS)
        outs = [self._request(part, src, tgt) for part in parts]
        sep = "" if tgt.startswith(("ja", "zh")) else " "
        return sep.join(o.strip() for o in outs if o.strip()).strip()

    def _request(self, text: str, src: str, tgt: str) -> str:
        params = {
            "client": "gtx", "sl": src, "tl": tgt,
            "dt": "t", "ie": "UTF-8", "oe": "UTF-8", "q": text,
        }
        last_error = ""
        for attempt in range(3):
            try:
                raw = self._fetch(self.endpoint, params, self.timeout)
            except urllib.error.HTTPError as e:
                body = ""
                try:
                    body = e.read().decode("utf-8", "replace")[:200]
                except Exception:
                    pass
                if e.code == 429:
                    last_error = "利用が集中しています"
                    time.sleep(1.0 * (attempt + 1))
                    continue
                raise EngineError(f"Google 翻訳エラー {e.code}：{body}")
            except (urllib.error.URLError, OSError) as e:
                last_error = str(e)[:160]
                time.sleep(0.5 * (attempt + 1))
                continue
            try:
                data = json.loads(raw)
            except ValueError as e:
                raise EngineError(
                    "Google 翻訳の応答を解析できませんでした（ネットワークを確認してください）。"
                ) from e
            out = self._extract(data)
            if out:
                return out
            raise EngineError("Google 翻訳から訳文が返りませんでした。もう一度お試しください。")
        raise EngineError(
            "Google 翻訳に接続できません。インターネット接続を確認してください。" + chr(10) + last_error
        )

    @staticmethod
    def _extract(data) -> str:
        if isinstance(data, dict):                       # /translate_a/t 形式
            sentences = data.get("sentences")
            if isinstance(sentences, list):
                return "".join(
                    str(s.get("trans") or "") for s in sentences if isinstance(s, dict)
                ).strip()
        if isinstance(data, list) and data and isinstance(data[0], list):
            buf = []
            for seg in data[0]:
                if isinstance(seg, list) and seg and isinstance(seg[0], str):
                    buf.append(seg[0])
            return "".join(buf).strip()
        return ""

    def describe(self) -> str:
        if getattr(self, "_offline_missing", False):
            return "内蔵 Google 翻訳（オフラインモデル未検出）"
        return "内蔵 Google 翻訳"


# ============================================================================
# オフライン翻訳（M2M100 + CTranslate2）
# ============================================================================
class _M2M100Tokenizer:
    """M2M100 の語彙 + SentencePiece だけを使う軽量トークナイザ。

    transformers / torch を持ち込まずに、配布物を小さく保つ。
    """

    _LANG_RE = re.compile(r"^__[a-z]{2,3}__$")

    def __init__(self, model_dir: str):
        import sentencepiece as spm

        with open(os.path.join(model_dir, "vocab.json"), encoding="utf-8") as f:
            vocab = json.load(f)
        with open(os.path.join(model_dir, "special_tokens_map.json"), encoding="utf-8") as f:
            special = json.load(f)
        self.token2id = {str(k): int(v) for k, v in vocab.items()}
        offset = len(vocab)
        for i, token in enumerate(special.get("additional_special_tokens") or []):
            self.token2id.setdefault(str(token), offset + i)
        self.id2token = {i: t for t, i in self.token2id.items()}
        # sentencepiece の C++ 実装は Windows の非 ASCII パスを開けないことがある。
        # モデルを Python で読んでから渡す（D:\桌面\翻译 のようなパスでも動く）。
        with open(os.path.join(model_dir, "sentencepiece.bpe.model"), "rb") as f:
            model_proto = f.read()
        self.sp = spm.SentencePieceProcessor(model_proto=model_proto)

    def encode_tokens(self, text: str, src: str) -> List[str]:
        pieces = self.sp.encode(text or "", out_type=str)
        return [f"__{src}__"] + list(pieces) + ["</s>"]

    def decode_tokens(self, tokens: Sequence[str]) -> str:
        items = list(tokens or [])
        if items and self._LANG_RE.match(items[0]):
            items = items[1:]
        if items and items[-1] == "</s>":
            items = items[:-1]
        return self.sp.decode(items).strip()


class M2M100Translator:
    """M2M100-418M（int8 / CPU）による完全オフライン翻訳。

    モデルと tokenizer は exe と同じ `models/m2m100-418m-int8/` に置く。
    ネットワーク接続は一切使わない。
    """

    id = "m2m100"
    supports_context = False
    use_glossary_tokens = True
    label = "オフライン M2M100"
    MAX_CHARS = 800

    def __init__(self, model_dir: Optional[str] = None, beam_size: Optional[int] = None,
                 max_batch: Optional[int] = None, device: str = "cpu",
                 compute_type: str = "int8"):
        self.model_dir = model_dir or config.offline_model_dir()
        self.beam_size = max(1, int(beam_size or config.OFFLINE_BEAM_SIZE))
        self.max_batch = max(1, int(max_batch or config.OFFLINE_MAX_BATCH))
        self.device = device
        self.compute_type = compute_type
        self._tokenizer = None
        self._translator = None
        self._lock = threading.Lock()

    @staticmethod
    def is_available(model_dir: Optional[str] = None) -> bool:
        folder = model_dir or config.offline_model_dir()
        required = ("model.bin", "sentencepiece.bpe.model", "vocab.json",
                    "special_tokens_map.json")
        return all(os.path.isfile(os.path.join(folder, name)) for name in required)

    def ensure_ready(self) -> None:
        if self._translator is not None:
            return
        if not self.is_available(self.model_dir):
            raise EngineError(
                "オフライン翻訳モデルが見つかりません。\n"
                f"次のフォルダに model.bin / sentencepiece.bpe.model / vocab.json を置いてください：\n"
                f"{self.model_dir}\n"
                "（軽量版にはモデルが含まれていません。オフライン版をお使いください。）"
            )
        try:
            import ctranslate2
        except ImportError as e:
            raise EngineError(
                "オフライン翻訳の実行ライブラリがありません。オフライン版を再インストールしてください。"
            ) from e
        try:
            with self._lock:
                if self._translator is not None:
                    return
                tokenizer = _M2M100Tokenizer(self.model_dir)
                translator = ctranslate2.Translator(
                    self.model_dir,
                    device=self.device,
                    compute_type=self.compute_type,
                    inter_threads=1,
                    intra_threads=0,
                )
                self._tokenizer = tokenizer
                self._translator = translator
        except EngineError:
            raise
        except Exception as e:
            raise EngineError(f"オフライン翻訳モデルを読み込めません：{e}") from e

    def translate_batch(self, texts: Sequence[str], direction: str,
                        contexts: Optional[Sequence[str]] = None,
                        hints: Optional[Sequence[str]] = None) -> List[str]:
        self.ensure_ready()
        items = list(texts)
        if not items:
            return []
        src_key, tgt_key = direction.split("-", 1)
        src = config.offline_lang(src_key)
        tgt = config.offline_lang(tgt_key)
        if src == tgt:
            return items

        outputs: List[List[str]] = [[] for _ in items]
        jobs = []       # (item_index, tokens)
        for i, text in enumerate(items):
            for part in split_for_request(text, self.MAX_CHARS):
                if not part.strip():
                    continue
                jobs.append((i, self._tokenizer.encode_tokens(part, src)))
        if not jobs:
            return ["" for _ in items]

        prefix = f"__{tgt}__"
        for start in range(0, len(jobs), self.max_batch):
            chunk = jobs[start:start + self.max_batch]
            try:
                with self._lock:
                    results = self._translator.translate_batch(
                        [tokens for _i, tokens in chunk],
                        target_prefix=[[prefix]] * len(chunk),
                        beam_size=self.beam_size,
                        max_decoding_length=512,
                        batch_type="examples",
                        max_batch_size=self.max_batch,
                    )
            except Exception as e:
                raise EngineError(f"オフライン翻訳に失敗しました：{e}") from e
            for (i, _tokens), result in zip(chunk, results):
                hypothesis = result.hypotheses[0] if result.hypotheses else []
                outputs[i].append(self._tokenizer.decode_tokens(hypothesis))

        sep = "" if tgt in ("ja", "zh") else " "
        return [sep.join(parts).strip() for parts in outputs]

    def describe(self) -> str:
        if not self.is_available(self.model_dir):
            return "オフライン M2M100（モデル未検出）"
        return "オフライン M2M100（ネット不要）"


# ============================================================================
# Google Cloud Translation v2（任意・API キー方式）
# ============================================================================
class GoogleV2Translator:
    id = "google-v2"
    supports_context = False
    use_glossary_tokens = True
    label = "Google Cloud Translation"

    def __init__(self, api_key: str, endpoint: Optional[str] = None,
                 timeout: float = 60.0, client_factory=None):
        self.api_key = (api_key or "").strip()
        self.endpoint = endpoint or config.GOOGLE_TRANSLATE_ENDPOINT
        self.timeout = timeout
        self._client_factory = client_factory

    def _client(self):
        if self._client_factory:
            return self._client_factory()
        return httpx.Client(timeout=self.timeout)

    def ensure_ready(self) -> None:
        if not self.api_key:
            raise EngineError(
                "Google Cloud Translation の API キーが未設定です。\n"
                "環境変数 GOOGLE_TRANSLATE_API_KEY を設定するか、\n"
                "内蔵 Google 翻訳（設定不要）でそのままお使いください。"
            )

    def translate_batch(self, texts: Sequence[str], direction: str,
                        contexts: Optional[Sequence[str]] = None,
                        hints: Optional[Sequence[str]] = None) -> List[str]:
        self.ensure_ready()
        src_key, tgt_key = direction.split("-", 1)
        src = config.lang_google(src_key)
        tgt = config.lang_google(tgt_key)
        outs: List[str] = []
        max_items = max(1, min(100, config.TRANSLATION_CHUNK))
        items = list(texts)
        # v2 は 1 リクエスト 30k 文字 / 128 セグメント。安全側で 5k 文字ずつに割る。
        chunks = []
        cur, cur_chars = [], 0
        for item in items:
            if cur and (len(cur) >= max_items or cur_chars + len(item) > 5000):
                chunks.append(cur)
                cur, cur_chars = [], 0
            cur.append(item)
            cur_chars += len(item)
        if cur:
            chunks.append(cur)
        for chunk in chunks:
            payload = {"q": chunk, "source": src, "target": tgt, "format": "text"}
            try:
                with self._client() as client:
                    resp = client.post(self.endpoint, params={"key": self.api_key}, json=payload)
            except httpx.HTTPError as e:
                raise EngineError(f"Google Cloud Translation に接続できません：{e}") from e

            if resp.status_code != 200:
                detail = resp.text[:300]
                try:
                    detail = resp.json().get("error", {}).get("message", detail)
                except ValueError:
                    pass
                hint = ""
                if resp.status_code in (401, 403):
                    hint = ("\n\nAPI キーの権限・課金・Translation API の有効化を確認してください。\n"
                            "https://console.cloud.google.com/apis/library/translate.googleapis.com")
                elif resp.status_code == 429:
                    hint = "\n\n割り当て（quota）を超えています。時間をおくか、課金設定を確認してください。"
                raise EngineError(f"Google Cloud Translation エラー {resp.status_code}：{detail}{hint}")

            try:
                data = resp.json()
                translations = data.get("data", {}).get("translations", [])
            except ValueError as e:
                raise EngineError(f"Google Cloud Translation の応答を解析できません：{resp.text[:200]}") from e
            if len(translations) != len(chunk):
                raise EngineError(
                    f"Google Cloud Translation の応答数が一致しません（要求 {len(chunk)} / 応答 {len(translations)}）"
                )
            outs.extend(html.unescape(t.get("translatedText", "")) for t in translations)
        return outs

    def describe(self) -> str:
        return "Google Cloud Translation"


def network_available(host: str = "translate.googleapis.com", port: int = 443,
                      timeout: float = 1.5) -> bool:
    """起動時の自動選択用。短時間だけ接続を試す。"""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _google_engine():
    key = config.google_api_key()
    if key:
        return GoogleV2Translator(key)
    return GoogleWebTranslator()


def build_engine(mode: Optional[str] = None):
    """翻訳エンジンを組み立てる。

    mode: auto / google / offline
      auto    : 起動時にネット接続を確認し、オンラインなら Google、オフラインなら M2M100
      google  : 内蔵 Google 翻訳（API キー不要）
      offline : M2M100（モデル同梱時のみ）
    """
    mode = (mode or config.engine_mode() or "auto").strip().lower()
    if mode == "offline":
        # モデルが無い場合も Google に戻さない。
        # M2M100Translator.ensure_ready() が「モデルが見つからない」と明示する。
        return M2M100Translator()
    if mode == "google":
        return _google_engine()
    # auto
    if config.offline_model_available() and not network_available():
        return M2M100Translator()
    return _google_engine()


def describe_engine(engine) -> str:
    try:
        return engine.describe()
    except Exception:
        return getattr(engine, "label", engine.__class__.__name__)


# ============================================================================
# キャッシュ
# ============================================================================
class TranslationCache:
    """原文（用語トークン保護後）+ 方向 + 文脈で訳文をキャッシュする。"""

    def __init__(self, path: str, enabled: bool = True):
        self.path = path
        self.enabled = enabled
        self.data: Dict[str, str] = {}
        self._dirty = False
        if enabled:
            self._load()

    def _load(self) -> None:
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                self.data = {str(k): str(v) for k, v in data.items()}
        except (OSError, ValueError):
            self.data = {}

    @staticmethod
    def make_key(engine_id: str, direction: str, text: str, context: str = "") -> str:
        raw = f"{engine_id}\x00{direction}\x00{context}\x00{text}".encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def get(self, key: str) -> Optional[str]:
        if not self.enabled:
            return None
        return self.data.get(key)

    def set(self, key: str, value: str) -> None:
        if not self.enabled:
            return
        self.data[key] = value
        self._dirty = True
        if len(self.data) > config.CACHE_LIMIT:
            # 古い順に捨てる（dict は挿入順）
            for old in list(self.data.keys())[: len(self.data) - config.CACHE_LIMIT]:
                self.data.pop(old, None)

    def save(self) -> None:
        if not self.enabled or not self._dirty:
            return
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False)
        os.replace(tmp, self.path)
        self._dirty = False

    def clear(self) -> None:
        self.data.clear()
        self._dirty = True


# ============================================================================
# パイプライン
# ============================================================================
@dataclass
class PipelineResult:
    pairs: List[dict]
    applied: int = 0
    missing: List[dict] = field(default_factory=list)   # 用語が訳文に無い
    warnings: List[str] = field(default_factory=list)
    elapsed: float = 0.0
    total: int = 0
    cached: int = 0


def _chunks(items, size):
    for i in range(0, len(items), size):
        yield items[i:i + size]


def translate_document(
    doc,
    engine,
    glossary: Glossary,
    cache: Optional[TranslationCache] = None,
    progress: Optional[Callable[[int, int], None]] = None,
    cancel: Optional[threading.Event] = None,
) -> PipelineResult:
    """Document の各文を翻訳して pair を返す。

    progress(done, total) はワーカースレッドから呼ばれる（UI 側で queue に入れる）。
    cancel がセットされたら Cancelled を投げる。
    """
    t0 = time.perf_counter()
    segments = doc.segments
    total = len(segments)
    result = PipelineResult(pairs=[], total=total)
    if total == 0:
        result.elapsed = time.perf_counter() - t0
        return result

    def report(done: int):
        if progress:
            progress(done, total)

    # 1) 用語保護 + キャッシュ照会
    pending = []          # (index, protected, context, hint, key)
    cached_count = 0
    for i, seg in enumerate(segments):
        use_tokens = getattr(engine, "use_glossary_tokens", False)
        protected = glossary.prepare(seg.text, doc.direction, use_tokens)
        context = segments[i - 1].text if (i > 0 and engine.supports_context) else ""
        hint = "; ".join(f"{e.source} → {e.target}" for e in protected.entries)
        # 用語集が変わったらキャッシュを無効化する（ヒントもキーに含める）
        cache_context = context + chr(31) + hint
        key = TranslationCache.make_key(engine.id, doc.direction, protected.text, cache_context)
        cached = cache.get(key) if cache else None
        if cached is not None:
            restored, _missing = glossary.restore(cached, protected)
            seg.translation = restored
            cached_count += 1
            result.applied += len(protected.entries)
            for e in glossary.verify(seg.text, restored, doc.direction):
                result.missing.append({
                    "sid": seg.sid, "source": e.source, "target": e.target, "sentence": seg.text,
                })
        else:
            pending.append((i, protected, context, hint, key))
    result.cached = cached_count
    report(cached_count)

    # 2) 未キャッシュ分をチャンク翻訳（オフラインは max_batch 単位）
    if engine.supports_context:
        chunk_size = 8
    else:
        chunk_size = max(1, config.TRANSLATION_CHUNK)
        max_batch = getattr(engine, "max_batch", None)
        if max_batch:
            chunk_size = min(chunk_size, max(1, int(max_batch)))
    done = cached_count
    for chunk in _chunks(pending, chunk_size):
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        texts = [p[1].text for p in chunk]
        contexts = [p[2] for p in chunk]
        hints = [p[3] for p in chunk]
        try:
            outputs = engine.translate_batch(texts, doc.direction, contexts, hints)
        except EngineError as e:
            # 認証・割当・接続エラーは全文字で同じ失敗になるので、分解せず即座に伝える
            msg = str(e)
            if len(chunk) == 1 or any(x in msg for x in ("401", "403", "429", "API キー", "APIキー", "接続できません")):
                raise
            # それ以外は1文ずつに分解して、失敗箇所を特定する
            outputs = []
            for one in chunk:
                outputs.extend(engine.translate_batch([one[1].text], doc.direction, [one[2]], [one[3]]))
        if len(outputs) != len(chunk):
            raise EngineError(f"翻訳エンジンの応答数が一致しません（{len(outputs)} / {len(chunk)}）")

        for (idx, protected, _context, _hint, key), output in zip(chunk, outputs):
            seg = segments[idx]
            restored, missing_tokens = glossary.restore(output or "", protected)
            # 品質ゲート: 原文に用語があるのに訳文に指定訳語が無い
            missing_entries = glossary.verify(seg.text, restored, doc.direction)
            for e in missing_entries:
                result.missing.append({
                    "sid": seg.sid,
                    "source": e.source,
                    "target": e.target,
                    "sentence": seg.text,
                })
            if not (restored or "").strip():
                result.warnings.append(f"第{seg.sid + 1}文の訳文が空です")
                restored = ""
            seg.translation = restored
            result.applied += len(protected.entries)
            if cache and output:
                cache.set(key, output)
            done += 1
        report(done)

    result.pairs = doc.pair_dicts()
    result.elapsed = time.perf_counter() - t0
    if cache:
        try:
            cache.save()
        except OSError:
            pass
    return result
