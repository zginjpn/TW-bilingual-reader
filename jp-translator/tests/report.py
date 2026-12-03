"""把 bench 结果渲染成对照表（人工评分用）。

用法：
    python tests/report.py tests/results/xxx-bench.json
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    runs = data["runs"]
    # 按 (pair, id) 索引每个模型的结果
    index = {}
    order = []
    for run in runs:
        for it in run["items"]:
            key = (it["pair"], it["id"])
            if key not in index:
                index[key] = {"src": it["src"], "ref": it["ref"], "tag": it["tag"]}
                order.append(key)
            index[key][run["model"]] = it["text"]

    models = [r["model"] for r in runs]
    for pair in sorted({k[0] for k in order}):
        print(f"\n## {pair}\n")
        for key in order:
            if key[0] != pair:
                continue
            row = index[key]
            print(f"**{key[1]}** [{row['tag']}]")
            print(f"- 日: {row['src']}")
            print(f"- 参考: {row['ref']}")
            for m in models:
                print(f"- {m}: {row.get(m, '(缺失)')}")
            print()

    print("\n## 速度\n")
    print("| 模型 | 预热(s) | 平均(s) | 中位(s) | 可疑思考链 |")
    print("|---|---|---|---|---|")
    for run in runs:
        w = run.get("warmup") or {}
        print(f"| {run['model']} | {w.get('wall','-')} | {run.get('mean_wall','-')} | {run.get('median_wall','-')} | {run.get('flagged','-')} |")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "results"))
