"""翻译质量/延迟评测：向日中双语测试集跑一遍，落 JSON 并渲染对照报告。

用法（项目根）：
    python tests/bench.py --model minicpm5-2b --base http://127.0.0.1:18080/v1
    python tests/bench.py --model xxx --pairs jp2zh
"""

import argparse
import json
import os
import statistics
import sys
import time
from datetime import datetime

import httpx

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS_DIR = os.path.join(HERE, "results")

TGTS = {
    "zh": {"label": "简体中文", "name": "Chinese (Simplified)", "code": "zh-Hans"},
    "en": {"label": "English", "name": "English", "code": "en"},
}

# 提示词风格（默认 doc：0.8B/2B 小模型实测最稳；fewshot 会让小模型加"你好/谢谢"）
PROMPTS = {
    "doc": {
        "system": (
            "あなたはプロの翻訳者です。"
            "ユーザーが入力した日本語を、指定された言語に翻訳してください。"
            "翻訳結果だけを出力し、説明や注釈は一切付けないでください。"
        ),
        "user": "次の日本語を{tgt}に翻訳してください。翻訳結果のみを出力：\n{text}",
    },
    "plain": {"system": "", "user": "把下面的日语翻译成{tgt}：\n{text}\n译文："},
    "fewshot": {
        "system": "你是专业翻译，只输出译文。",
        "user": (
            "把下面的日语翻译成{tgt}。只输出译文，不要解释。\n\n"
            "日语：こんにちは\n译文：你好\n\n"
            "日语：ありがとうございます\n译文：谢谢\n\n"
            "日语：{text}\n译文："
        ),
    },
}

SAMPLINGS = {
    "greedy": {"temperature": 0.0, "top_p": 1.0, "top_k": 1, "repeat_penalty": 1.0, "presence_penalty": 0.0},
    "trans": {"temperature": 0.3, "top_p": 0.9, "top_k": 20, "repeat_penalty": 1.05, "presence_penalty": 0.0},
    "official": {"temperature": 1.0, "top_p": 1.0, "top_k": 20, "repeat_penalty": 1.0, "presence_penalty": 2.0},
}


def build_messages(style, text, tgt_key):
    p = PROMPTS[style]
    msgs = []
    if p["system"]:
        msgs.append({"role": "system", "content": p["system"]})
    msgs.append({"role": "user", "content": p["user"].format(tgt=TGTS[tgt_key]["label"], text=text)})
    return msgs


def translate(base, model, messages, sampling, timeout, backend="openai"):
    """backend=openai → /v1/chat/completions（llama.cpp / LM Studio / vLLM）
    backend=ollama → /api/chat"""
    if backend == "ollama":
        payload = {
            "model": model,
            "messages": messages,
            "stream": False,
            "think": False,
            "options": {**sampling, "num_predict": 512},
        }
        url = f"{base}/api/chat"
    else:
        payload = {
            "model": model,
            "messages": messages,
            "stream": False,
            "max_tokens": 512,
            "chat_template_kwargs": {"enable_thinking": False},
            **sampling,
        }
        url = f"{base}/chat/completions"

    t0 = time.perf_counter()
    with httpx.Client(timeout=timeout) as c:
        r = c.post(url, json=payload)
    dt = time.perf_counter() - t0
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
    d = r.json()
    if backend == "ollama":
        msg = d.get("message", {})
        usage = d
    else:
        msg = d.get("choices", [{}])[0].get("message", {})
        usage = d.get("usage", {}) or {}
    text = (msg.get("content") or "").strip()
    reasoning = (msg.get("reasoning_content") or "").strip()
    comp = usage.get("completion_tokens") or usage.get("eval_count") or 0
    return {
        "text": text,
        "reasoning_len": len(reasoning),
        "wall": round(dt, 3),
        "completion_tokens": comp,
        "tok_s": round(comp / dt, 1) if dt > 0 and comp else 0.0,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:18080/v1")
    ap.add_argument("--model", default="minicpm5-2b")
    ap.add_argument("--backend", default="openai", choices=["openai", "ollama"])
    ap.add_argument("--style", default="doc", choices=list(PROMPTS))
    ap.add_argument("--sampling", default="greedy", choices=list(SAMPLINGS))
    ap.add_argument("--pairs", nargs="+", default=["jp2zh", "jp2en"], choices=["jp2zh", "jp2en"])
    ap.add_argument("--testset", default=os.path.join(HERE, "jp_testset.json"))
    ap.add_argument("--timeout", type=float, default=180)
    ap.add_argument("--tag", default="")
    args = ap.parse_args()

    base = args.base.rstrip("/")
    os.makedirs(RESULTS_DIR, exist_ok=True)
    with open(args.testset, encoding="utf-8") as f:
        testset = json.load(f)

    run = {
        "model": args.model,
        "base": base,
        "backend": args.backend,
        "style": args.style,
        "sampling": SAMPLINGS[args.sampling],
        "started": datetime.now().isoformat(timespec="seconds"),
        "items": [],
    }
    print(f"=== {args.model} @ {base} | {args.style}/{args.sampling} ===", flush=True)

    for pair in args.pairs:
        tgt = "zh" if pair == "jp2zh" else "en"
        for it in testset[pair]:
            try:
                r = translate(base, args.model, build_messages(args.style, it["src"], tgt), SAMPLINGS[args.sampling], args.timeout, args.backend)
            except Exception as e:
                r = {"text": "", "wall": 0, "tok_s": 0, "reasoning_len": 0, "error": str(e)}
            r.update({"id": it["id"], "pair": pair, "src": it["src"], "ref": it["ref"], "tag": it["tag"]})
            run["items"].append(r)
            print(f"  [{it['id']}] {r['wall']}s {r.get('tok_s',0)}t/s r={r.get('reasoning_len',0)} | {r['text'][:56]}", flush=True)

    walls = [i["wall"] for i in run["items"] if i.get("wall")]
    run["median_wall"] = round(statistics.median(walls), 3) if walls else 0
    run["mean_wall"] = round(statistics.mean(walls), 3) if walls else 0
    run["p90_wall"] = round(sorted(walls)[int(len(walls) * 0.9) - 1], 3) if walls else 0
    run["errors"] = sum(1 for i in run["items"] if i.get("error"))
    run["with_reasoning"] = sum(1 for i in run["items"] if i.get("reasoning_len"))

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out = os.path.join(RESULTS_DIR, f"{stamp}-bench{('-' + args.tag) if args.tag else ''}.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(run, f, ensure_ascii=False, indent=2)
    print(
        f"\n中位 {run['median_wall']}s | 平均 {run['mean_wall']}s | P90 {run['p90_wall']}s | "
        f"错误 {run['errors']} | 带思考链 {run['with_reasoning']}"
    )
    print(f"写出: {out}")
    return out


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
