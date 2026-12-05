"""范文整篇输入 → 逐段批改的两层非AI对齐。

层1 段级：词袋 containment 相似度 + 贪心一对一匹配（与顺序无关→免疫换序）；
        未匹配段回退 merged（多段合一）/ missing（漏段）/ extra（多段）。
层2 段内：词级 Levenshtein DP + 回溯 → equal/sub/ins/del 逐词 ops 与准确率。
兜底：匹配率过低且边界混乱时，全文词级 Needleman-Wunsch 再按 ref 段偏移切分。
"""
import re
from collections import Counter


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def split_paragraphs(text: str) -> list[str]:
    parts = re.split(r"\n\s*\n", (text or "").strip())
    if len(parts) <= 1:                      # 单换行分段也支持
        parts = re.split(r"\n+", (text or "").strip())
    return [p.strip() for p in parts if p.strip()]


def para_containment(ref: list[str], usr: list[str]) -> float:
    """多重集交集 / len(ref)：非对称，容忍用户多写/合并。"""
    if not ref:
        return 0.0
    inter = sum((Counter(ref) & Counter(usr)).values())
    return inter / len(ref)


def word_diff(ref: list[str], usr: list[str]) -> dict:
    """词级编辑距离 DP + 回溯。acc = equal / len(ref)（召回口径）。"""
    m, n = len(ref), len(usr)
    dp = [[0] * (n + 1) for _ in range(m + 1)]
    for i in range(m + 1):
        dp[i][0] = i
    for j in range(n + 1):
        dp[0][j] = j
    for i in range(1, m + 1):
        for j in range(1, n + 1):
            cost = 0 if ref[i - 1] == usr[j - 1] else 1
            dp[i][j] = min(dp[i - 1][j - 1] + cost,
                           dp[i - 1][j] + 1, dp[i][j - 1] + 1)
    ops = []
    i, j = m, n
    while i > 0 or j > 0:
        if i > 0 and j > 0 and dp[i][j] == dp[i - 1][j - 1] + (
                0 if ref[i - 1] == usr[j - 1] else 1):
            op = "equal" if ref[i - 1] == usr[j - 1] else "sub"
            ops.append({"op": op, "ref": ref[i - 1], "usr": usr[j - 1]})
            i -= 1
            j -= 1
        elif i > 0 and dp[i][j] == dp[i - 1][j] + 1:
            ops.append({"op": "del", "ref": ref[i - 1], "usr": None})
            i -= 1
        else:
            ops.append({"op": "ins", "ref": None, "usr": usr[j - 1]})
            j -= 1
    ops.reverse()
    equal = sum(1 for o in ops if o["op"] == "equal")
    return {"ops": ops, "acc": (equal / m if m else 0.0), "equal": equal,
            "sub": sum(1 for o in ops if o["op"] == "sub"),
            "ins": sum(1 for o in ops if o["op"] == "ins"),
            "del": sum(1 for o in ops if o["op"] == "del")}


def _greedy_match(refs: list, usrs: list, thr: float):
    pairs = []
    for i, r in enumerate(refs):
        for j, u in enumerate(usrs):
            s = para_containment(r, u)
            if s >= thr:
                pairs.append((s, i, j))
    pairs.sort(reverse=True)
    used_r, used_u, matched = set(), set(), []
    for s, i, j in pairs:
        if i in used_r or j in used_u:
            continue
        used_r.add(i)
        used_u.add(j)
        matched.append((i, j, s))
    return matched, used_r, used_u


def grade_paragraphs(ref_paragraphs: list[str], user_paragraphs: list[str]) -> dict:
    """按段索引一对一匹配（不做跨段对齐）：第 i 段只跟参考第 i 段比。"""
    refs = [tokenize(p) for p in ref_paragraphs]
    usrs = [tokenize(p) for p in user_paragraphs]
    results = []
    for i, r in enumerate(refs):
        u = usrs[i] if i < len(usrs) else []
        results.append({"index": i, "flag": "para",
                        "usr_index": i if i < len(usrs) else None,
                        **word_diff(r, u)})
    total = sum(len(r) for r in refs)
    overall = (sum(x["equal"] for x in results) / total) if total else 0.0
    return {"paragraphs": results, "extra": [], "overall_acc": overall,
            "matched": len(refs)}


def align_essay(ref_paragraphs: list[str], user_text: str, thr: float) -> dict:
    refs = [tokenize(p) for p in ref_paragraphs]
    usrs = [tokenize(p) for p in split_paragraphs(user_text)]
    n_ref = len(refs)
    results = [None] * n_ref
    used_u = set()
    flat_r = [t for r in refs for t in r]

    if n_ref == 0:
        return {"paragraphs": [], "extra": list(range(len(usrs))),
                "overall_acc": 0.0, "matched": 0}

    # 单块（用户未分段 / 全合并）：仅当整块确实覆盖大部分 ref 才按合并召回
    if (len(usrs) == 1 and n_ref > 1
            and para_containment(flat_r, usrs[0]) >= thr):
        for i, r in enumerate(refs):
            d = word_diff(r, usrs[0])
            results[i] = {"index": i, "flag": "merged", "usr_index": 0, **d}
        used_u.add(0)
    else:
        matched, used_r, used_u = _greedy_match(refs, usrs, thr)
        for i, j, s in matched:
            results[i] = {"index": i, "flag": "matched", "usr_index": j,
                          **word_diff(refs[i], usrs[j])}
        # 未匹配 ref：回退到任一 usr 段（合并场景）；低重叠标 weak 而非漏段
        for i in range(n_ref):
            if results[i] is not None:
                continue
            best_j, best_s = None, 0.0
            for j, u in enumerate(usrs):
                s = para_containment(refs[i], u)
                if s > best_s:
                    best_j, best_s = j, s
            if best_j is not None and best_s >= thr:
                results[i] = {"index": i, "flag": "merged", "usr_index": best_j,
                              **word_diff(refs[i], usrs[best_j])}
                used_u.add(best_j)
            elif best_j is not None and best_s >= 0.25:
                results[i] = {"index": i, "flag": "weak", "usr_index": best_j,
                              **word_diff(refs[i], usrs[best_j])}
                used_u.add(best_j)
            else:
                results[i] = {"index": i, "flag": "missing", "usr_index": None,
                              **word_diff(refs[i], [])}
        # 兜底：匹配率过低 → 全文 NW 再按 ref 段偏移切分
        covered = sum(1 for r in results if r["flag"] != "missing")
        if usrs and covered / n_ref < 0.5:
            flat_u = [t for u in usrs for t in u]
            whole = word_diff(flat_r, flat_u)
            off = 0
            for i, r in enumerate(refs):
                seg_ops = [o for o in whole["ops"]
                           if o["ref"] is not None][off:off + len(r)]
                off += len(r)
                eq = sum(1 for o in seg_ops if o["op"] == "equal")
                results[i] = {"index": i, "flag": "nw", "usr_index": None,
                              "ops": seg_ops, "acc": (eq / len(r) if r else 0.0),
                              "equal": eq,
                              "sub": sum(1 for o in seg_ops if o["op"] == "sub"),
                              "ins": 0,
                              "del": sum(1 for o in seg_ops if o["op"] == "del")}

    extra = [j for j in range(len(usrs)) if j not in used_u]
    total_ref = sum(len(r) for r in refs)
    overall = (sum(r["equal"] for r in results) / total_ref) if total_ref else 0.0
    return {"paragraphs": results, "extra": extra, "overall_acc": overall,
            "matched": sum(1 for r in results if r["flag"] == "matched")}
