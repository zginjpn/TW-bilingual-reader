"""音声読み上げ（TTS）。

Windows 標準の音声合成 (System.Speech / SAPI) を優先し、
その言語の音声が入っていない場合だけオンライン音声へフォールバックする。

    tts = SpeechEngine()
    ok = tts.speak("半円", "ja")      # ブロッキング（ワーカースレッドから呼ぶ）
    tts.stop()                         # 再生中止

UI を固めないため、実際の合成・再生はすべて呼び出し側のスレッドで行う。
"""

from __future__ import annotations

import base64
import ctypes
import hashlib
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request

import config

_CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
_GOOGLE_TTS = "https://translate.google.com/translate_tts"
_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)

# オンラインTTSの1リクエスト上限（Google 側はおよそ200文字）
_ONLINE_CHUNK = 180


def split_text(text: str, limit: int = _ONLINE_CHUNK):
    """長い文を読み上げ用に分割する。句点・ピリオドを優先。"""
    text = re.sub(r"\s+", " ", (text or "")).strip()
    if not text:
        return []
    if len(text) <= limit:
        return [text]
    parts = re.split(r"(?<=[。．！？!?;；])", text)
    out = []
    buf = ""
    for part in parts:
        part = part.strip()
        if not part:
            continue
        if len(part) > limit:
            if buf:
                out.append(buf)
                buf = ""
            for i in range(0, len(part), limit):
                out.append(part[i:i + limit])
            continue
        if len(buf) + len(part) > limit and buf:
            out.append(buf)
            buf = part
        else:
            buf += part
    if buf:
        out.append(buf)
    return [s for s in out if s]


def _normalize_lang(lang: str) -> str:
    key = (lang or "").lower().split("-")[0]
    return key if key in config.WAKURO_LANGUAGES else "en"


def _culture_matches(culture: str, lang: str) -> bool:
    culture = (culture or "").lower()
    lang = _normalize_lang(lang)
    return culture.startswith(lang)


def _ps_quote(value: str) -> str:
    """PowerShell のシングルクォート文字列用エスケープ。"""
    return (value or "").replace("'", "''")


def _run_powershell(script: str, timeout: float = 90):
    """PowerShell をウィンドウなしで実行する。"""
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    cmd = [
        "powershell.exe", "-NoProfile", "-NonInteractive",
        "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded,
    ]
    return subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout, creationflags=_CREATE_NO_WINDOW,
    )


def installed_voices(timeout: float = 20):
    """インストール済みの SAPI 音声 [(name, culture), ...] を返す。"""
    if sys.platform != "win32":
        return []
    script = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.GetInstalledVoices() | ForEach-Object {
    if ($_.Enabled) { $_.VoiceInfo.Name + '|' + $_.VoiceInfo.Culture.Name }
}
$s.Dispose()
exit 0
"""
    try:
        proc = _run_powershell(script, timeout=timeout)
    except (OSError, subprocess.SubprocessError, ValueError):
        return []
    if proc.returncode != 0:
        return []
    voices = []
    for line in (proc.stdout or "").splitlines():
        line = line.strip()
        if not line or "|" not in line:
            continue
        name, culture = line.split("|", 1)
        name = name.strip().lstrip(chr(0xFEFF))
        if name:
            voices.append((name, culture.strip()))
    return voices


def _mci_send(command: str, buffer):
    """mciSendStringW の薄いラッパー。戻り値 (コード, エラー文字列)。"""
    if sys.platform != "win32":
        return 1, "MCI unavailable"
    try:
        winmm = ctypes.WinDLL("winmm")
    except OSError:
        return 1, "winmm.dll not found"
    err = winmm.mciSendStringW(command, buffer, len(buffer), None)
    if err:
        msg = ctypes.create_unicode_buffer(512)
        try:
            winmm.mciGetErrorStringW(err, msg, len(msg))
        except Exception:
            pass
        return err, msg.value or f"MCI error {err}"
    return 0, ""


class SpeechEngine:
    """Windows SAPI + オンラインTTS の読み上げエンジン。"""

    def __init__(self):
        self._lock = threading.Lock()
        self._speak_lock = threading.Lock()
        self._stop = threading.Event()
        self._proc = None
        self._alias = ""
        self._voices = None
        self._voices_checked = 0.0
        self._cache_dir = os.path.join(config.CACHE_DIR, "tts")
        self._last_error = ""

    # ------------------------------------------------------------ public
    def available(self) -> bool:
        return sys.platform == "win32"

    def voices(self, refresh: bool = False):
        """音声一覧。キャッシュは 10 分。"""
        now = time.time()
        if refresh or self._voices is None or now - self._voices_checked > 600:
            self._voices = installed_voices()
            self._voices_checked = now
        return list(self._voices or [])

    def voice_for(self, lang: str):
        voices = self.voices()
        exact = [v for v in voices if _culture_matches(v[1], lang)]
        if exact:
            # ja-JP / en-US などを優先
            def rank(item):
                culture = item[1].lower()
                lang_key = _normalize_lang(lang)
                if lang_key == "ja":
                    return 0 if culture == "ja-jp" else 1
                if lang_key == "en":
                    return 0 if culture == "en-us" else 1
                if lang_key == "zh":
                    return 0 if culture in ("zh-cn", "zh-tw") else 1
                if lang_key == "pt":
                    return 0 if culture == "pt-br" else 1
                if lang_key == "vi":
                    return 0 if culture == "vi-vn" else 1
                return 0
            exact.sort(key=rank)
            return exact[0]
        return None

    def speak(self, text: str, lang: str = "ja") -> str:
        """テキストを読み上げる（ブロッキング）。エラー時はメッセージを返す。"""
        with self._speak_lock:
            return self._speak_locked(text, lang)

    def _speak_locked(self, text: str, lang: str) -> str:
        text = (text or "").strip()
        if not text:
            return "読み上げる文字がありません"
        if not self.available():
            return "音声読み上げは Windows でのみ利用できます"
        if not config.tts_enabled():
            return "音声読み上げは設定でOFFになっています"
        self.stop()
        with self._lock:
            self._stop.clear()
        lang = _normalize_lang(lang)
        self._last_error = ""

        voice = self.voice_for(lang)
        if voice is not None:
            err = self._speak_local(text, lang)
            if err is None:
                return ""
            # SAPI で失敗した場合もオンラインを試す
            self._last_error = err

        if not config.tts_online():
            if self._last_error:
                return self._last_error
            label = config.lang_label(lang)
            return (
                f"このPCには{label}の音声が入っていません。"
                "設定→音声読み上げ→「オンライン音声を使う」をONにするか、"
                "Windows の音声パックを追加してください。"
            )
        err = self._speak_online(text, lang)
        if err is None:
            return ""
        if self._last_error:
            return self._last_error
        return err

    def stop(self):
        """再生を止める。"""
        self._stop.set()
        proc = self._proc
        self._proc = None
        if proc is not None:
            try:
                proc.terminate()
            except OSError:
                pass
        # MCI の停止は再生スレッド自身が _stop を見て行う。
        # （MCI のエイリアスはスレッドをまたぐと操作できないため）

    def shutdown(self):
        self.stop()

    # ------------------------------------------------------------ local SAPI
    def _speak_local(self, text: str, lang: str):
        if sys.platform != "win32":
            return "音声読み上げは Windows でのみ利用できます"
        voice = self.voice_for(lang)
        if voice is None:
            return "この言語の音声がありません"
        name, _culture = voice
        text_b64 = base64.b64encode(text.encode("utf-8")).decode("ascii")
        with tempfile.TemporaryDirectory(prefix="jp_tts_") as tmpdir:
            wav = os.path.join(tmpdir, "speech.wav")
            script = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Speech
$text = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('__TEXT_B64__'))
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
$synth.Rate = __RATE__
$synth.Volume = 100
$voice = $synth.GetInstalledVoices() | Where-Object {
    $_.Enabled -and ($_.VoiceInfo.Name -eq '__VOICE_NAME__')
} | Select-Object -First 1
if ($voice -eq $null) { exit 4 }
$synth.SelectVoice($voice.VoiceInfo.Name)
$synth.SetOutputToWaveFile('__WAV__')
$synth.Speak($text)
$synth.Dispose()
exit 0
"""
            script = (
                script.replace("__TEXT_B64__", text_b64)
                .replace("__RATE__", str(int(config.tts_rate())))
                .replace("__VOICE_NAME__", _ps_quote(name))
                .replace("__WAV__", _ps_quote(wav))
            )
            try:
                with self._lock:
                    proc = subprocess.Popen(
                        [
                            "powershell.exe", "-NoProfile", "-NonInteractive",
                            "-ExecutionPolicy", "Bypass", "-EncodedCommand",
                            base64.b64encode(script.encode("utf-16-le")).decode("ascii"),
                        ],
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                        text=True, encoding="utf-8", errors="replace",
                        creationflags=_CREATE_NO_WINDOW,
                    )
                    self._proc = proc
                try:
                    _out, err = proc.communicate(timeout=120)
                finally:
                    self._proc = None
                if self._stop.is_set():
                    return ""
                if proc.returncode == 4:
                    return "この言語の音声がありません"
                if proc.returncode != 0:
                    return "音声合成に失敗しました" + ((": " + err.strip()[:120]) if err.strip() else "")
                if not os.path.exists(wav) or os.path.getsize(wav) < 100:
                    return "音声ファイルを作成できませんでした"
                if self._stop.is_set():
                    return ""
                return self._play_media(wav, "waveaudio")
            except subprocess.TimeoutExpired:
                try:
                    proc.kill()
                except Exception:
                    pass
                return "音声合成がタイムアウトしました"
            except OSError as e:
                return f"音声合成を起動できません: {e}"

    # ------------------------------------------------------------ online
    def _speak_online(self, text: str, lang: str):
        if sys.platform != "win32":
            return "音声読み上げは Windows でのみ利用できます"
        chunks = split_text(text)
        if not chunks:
            return "読み上げる文字がありません"
        try:
            os.makedirs(self._cache_dir, exist_ok=True)
        except OSError:
            pass
        tts_lang = config.lang_tts(lang)
        for chunk in chunks:
            if self._stop.is_set():
                return ""
            path, err = self._download(chunk, tts_lang)
            if path is None:
                return err or "オンライン音声を取得できませんでした"
            err = self._play_media(path, "mpegvideo")
            if err:
                return err
            if self._stop.is_set():
                return ""
        return None

    def _download(self, text: str, lang: str):
        key = hashlib.sha1((lang + "\x1f" + text).encode("utf-8")).hexdigest()
        path = os.path.join(self._cache_dir, key + ".mp3")
        if os.path.exists(path) and os.path.getsize(path) > 200:
            return path, None
        params = urllib.parse.urlencode({
            "ie": "UTF-8", "client": "tw-ob", "tl": lang,
            "q": text, "ttsspeed": "1",
        })
        req = urllib.request.Request(_GOOGLE_TTS + "?" + params, headers={"User-Agent": _UA})
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = resp.read()
                ctype = resp.headers.get("Content-Type", "")
        except Exception as e:
            return None, "オンライン音声に接続できません（オフラインですか？）: " + str(e)[:100]
        if not data or len(data) < 500 or "audio" not in ctype.lower():
            return None, "オンライン音声の応答が不正です"
        try:
            with open(path, "wb") as f:
                f.write(data)
            return path, None
        except OSError:
            return None, "音声キャッシュに保存できません"

    def _play_media(self, path: str, mci_type: str):
        """MCI で非同期再生し、同じスレッドで停止要求を監視する。"""
        if self._stop.is_set():
            return ""
        alias = "jptts_%d" % int(time.time() * 1000)
        buf = ctypes.create_unicode_buffer(1024)
        err, msg = _mci_send(f'open "{path}" type {mci_type} alias {alias}', buf)
        if err:
            return "音声を再生できません: " + msg
        self._alias = alias
        try:
            err, msg = _mci_send(f'play {alias}', buf)
            if err:
                return "音声を再生できません: " + msg
            deadline = time.time() + 600
            while time.time() < deadline:
                if self._stop.is_set():
                    return ""
                err, _ = _mci_send(f'status {alias} mode', buf)
                if err or buf.value in ("stopped", ""):
                    return ""
                time.sleep(0.05)
            return "音声の再生がタイムアウトしました"
        finally:
            self._alias = ""
            _mci_send(f'stop {alias}', buf)
            _mci_send(f'close {alias}', buf)

# 単体テスト用の小さな入口（audio は鳴らさない）
if __name__ == "__main__":
    print("voices:", installed_voices())
    print("split:", split_text("あ" * 400)[:2])
