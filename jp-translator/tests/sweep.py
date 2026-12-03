"""0.8B 小模型的 prompt/采样参数扫描：同一批句子跑多组配置，人工挑最优。

用法: python tests/sweep.py --model qwen35-0.8b --base http://127.0.0.1:18080/v1
"""

import argparse
import json
import os
import statistics
import time

import httpx

HERE = os.path.dirname(os.path.abspath(__file__))

# 四套提示词（都不含思考链诱导）
PROMPTS = {
    "A_doc": {
        "system": (
            "あなたはプロの翻訳者です。"
            "ユーザーが入力した日本語を、指定された言語に翻訳してください。"
            "翻訳結果だけを出力し、説明や注釈は一切付けないでください。"
        ),
        "user": "次の日本語を{tgt}に翻訳してください。翻訳結果のみを出力：\n{text}",
    },
    "B_fewshot": {
        "system": "你是专业翻译，只输出译文。",
        "user": (
            "把下面的日语翻译成{tgt}。只输出译文，不要解释。\n\n"
            "日语：こんにちは\n译文：你好\n\n"
            "日语：ありがとうございます\n译文：谢谢\n\n"
            "日语：{text}\n译文："
        ),
    },
    "C_zh_direct": {
        "system": "你是一名专业的日语翻译。把用户给的日语翻译成{tgt}，只输出译文本身。",
        "user": "{text}",
    },
    "D_plain": {
        "system": "",
        "user": "把下面的日语翻译成{tgt}：\n{text}\n译文：",
    },
}

SAMPLINGS = {
    "S1_official": {"temperature": 1.0, "top_p": 1.0, "top_k": 20, "presence_penalty": 2.0, "repeat_penalty": 1.0},
    "S2_trans": {"temperature": 0.3, "top_p": 0.9, "top_k": 20, "presence_penalty": 0.0, "repeat_penalty": 1.05},
}

TGTS = {"zh": "简体中文", "en": "English"}


def ask(base, model, prompt, target, text, sampling, timeout=120):
    msgs = []
    if prompt["system"]:
        msgs.append({"role": "system", "content": prompt["system"]})
    msgs.append({"role": "user", "content": prompt["user"].format(tgt=TGTS[target], text=text)})
    payload = {
        "model": model,
        "messages": msgs,
        "stream": False,
        "max_tokens": 512,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    payload.update(sampling)
    t0 = time.perf_counter()
    r = httpx.post(f"{base}/chat/completions", json=payload, timeout=timeout)
    dt = time.perf_counter() - t0
    if r.status_code != 200:
        return f"[HTTP {r.status_code}] {r.text[:120]}", dt
    d = r.json()
    msg = d.get("choices", [{}])[0].get("message", {})
    out = (msg.get("content") or "").strip()
    if msg.get("reasoning_content"):
        out = "[有思考链] " + out
    return out, dt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:18080/v1")
    ap.add_argument("--model", default="qwen35-0.8b")
    ap.add_argument("--n", type=int, default=6, help="抽样句数")
    ap.add_argument("--target", default="zh", choices=["zh", "en"])
    args = ap.parse_args()

    base = args.base.rstrip("/")
    with open(os.path.join(HERE, "jp_testset.json"), encoding="utf-8") as f:
        items = json.load(f)["jp2zh" if args.target == "zh" else "jp2en"][: args.n]

    summary = []
    for pname, prompt in PROMPTS.items():
        for sname, sampling in SAMPLINGS.items():
            outs, ts = [], []
            for it in items:
                out, dt = ask(base, args.model, prompt, args.target, it["src"], sampling)
                outs.append((it["id"], it["src"], it["ref"], out))
                ts.append(dt)
            flags = sum(1 for _i, _s, _r, o in outs if "思考链" in o or "thinking" in o.lower())
            print(f"\n=== {pname} × {sname} | 中位 {statistics.median(ts):.2f}s | 思考链 {flags}/{len(outs)} ===")
            for i, src, ref, out in outs:
                print(f"  [{i}] {src}")
                print(f"       参考: {ref}")
                print(f"       输出: {out}")
            summary.append((pname, sname, round(statistics.median(ts), 3)))

    print("\n=== 汇总 (中位延迟) ===")
    for p, s, m in summary:
        print(f"  {p:<12} {s:<12} {m}s")


if __name__ == "__main__":
    main()
