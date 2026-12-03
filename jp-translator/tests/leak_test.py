"""语言泄漏检测：目标中文时，输出是否跑成英文/其它语言。

用法: python tests/leak_test.py --model minicpm5-2b
"""

import json
import os
import re
import statistics
import time

import httpx

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.getenv("LEAK_BASE", "http://127.0.0.1:18080/v1")

SYS_JA = (
    "あなたはプロの翻訳者です。"
    "ユーザーが入力した日本語を、指定された言語に翻訳してください。"
    "翻訳結果だけを出力し、説明や注釈は一切付けないでください。"
)
USER_BASE = "次の日本語を{tgt}に翻訳してください。翻訳結果のみを出力：\n{text}"

CONFIGS = {
    "P1_doc_t03": {
        "system": SYS_JA,
        "user": USER_BASE,
        "sampling": {"temperature": 0.3, "top_p": 0.9, "top_k": 20, "repeat_penalty": 1.05},
    },
    "P2_lock_t03": {
        "system": SYS_JA + "必ず指定された言語のみで出力し、英語など他の言語は絶対に使わないでください。",
        "user": USER_BASE + "（中国語（簡体字）のみで出力）",
        "sampling": {"temperature": 0.3, "top_p": 0.9, "top_k": 20, "repeat_penalty": 1.05},
    },
    "P3_lock_greedy": {
        "system": SYS_JA + "必ず指定された言語のみで出力し、英語など他の言語は絶対に使わないでください。",
        "user": USER_BASE + "（中国語（簡体字）のみで出力）",
        "sampling": {"temperature": 0.0, "top_p": 1.0, "top_k": 1, "repeat_penalty": 1.0},
    },
    "P4_doc_greedy": {
        "system": SYS_JA,
        "user": USER_BASE,
        "sampling": {"temperature": 0.0, "top_p": 1.0, "top_k": 1, "repeat_penalty": 1.0},
    },
}


def is_zh(text):
    """粗判：输出是否以中文为主（CJK 字数 >= 拉丁字母数，且不含成句英文）。"""
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    if cjk == 0:
        return False
    return cjk >= latin


def ask(model, cfg, text, tgt="简体中文", timeout=120):
    msgs = []
    if cfg["system"]:
        msgs.append({"role": "system", "content": cfg["system"]})
    msgs.append({"role": "user", "content": cfg["user"].format(tgt=tgt, text=text)})
    payload = {
        "model": model,
        "messages": msgs,
        "stream": False,
        "max_tokens": 256,
        "chat_template_kwargs": {"enable_thinking": False},
        **cfg["sampling"],
    }
    t0 = time.perf_counter()
    r = httpx.post(f"{BASE}/chat/completions", json=payload, timeout=timeout)
    dt = time.perf_counter() - t0
    d = r.json()
    m = d.get("choices", [{}])[0].get("message", {})
    return (m.get("content") or "").strip(), dt


def main(model="minicpm5-2b"):
    with open(os.path.join(HERE, "jp_testset.json"), encoding="utf-8") as f:
        items = json.load(f)["jp2zh"]

    for name, cfg in CONFIGS.items():
        leaks, ts, rows = [], [], []
        for it in items:
            out, dt = ask(model, cfg, it["src"])
            ts.append(dt)
            ok = is_zh(out)
            if not ok:
                leaks.append(it["id"])
            rows.append((it["id"], it["ref"], out, ok))
        print(f"\n=== {name} | 中位 {statistics.median(ts):.2f}s | 语言泄漏 {len(leaks)}/{len(items)} {leaks} ===")
        for i, ref, out, ok in rows:
            if not ok:
                print(f"  泄漏 [{i}] {out[:70]}")
        for i, ref, out, ok in rows[:4]:
            print(f"  例   [{i}] ref={ref} | out={out[:60]}")


if __name__ == "__main__":
    import sys

    main(sys.argv[1] if len(sys.argv) > 1 else "minicpm5-2b")
