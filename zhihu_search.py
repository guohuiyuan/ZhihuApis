# -*- coding: utf-8 -*-
"""知乎站内搜索（search_v3），支持综合/问题/用户/专栏/话题 + 翻页。

用法：
    python zhihu_search.py "主诊断选择 ICD"
    python zhihu_search.py "ICD-10 编码" --type question --pages 3
    python zhihu_search.py "病案编码" --pages 5 --out icd_search.json
    python zhihu_search.py "编码" --type column

说明：
  - 只支持 t=general / question / people / column / topic；answer、article、content、video
    这些不是知乎搜索页的标签页，接口会返回空数组。
  - t=general 的 article/answer 结果里 object.content 是整篇正文 HTML，可直接落库。
  - cookie 从 cookie.txt 读；必须登录态，d_c0 参与 x-zse-96 签名。
"""
import html
import re
import sys
import time
from urllib.parse import quote

from pathlib import Path

SEARCH = "https://www.zhihu.com/api/v4/search_v3"
VERTICALS = ("general", "question", "people", "column", "topic")


def strip_tags(s):
    s = re.sub(r"<br\s*/?>", "\n", s or "")
    s = re.sub(r"</p>", "\n", s)
    s = re.sub(r"<[^>]+>", "", s)
    return html.unescape(s).strip()


def web_url(o):
    ty, oid = o.get("type"), o.get("id")
    if ty == "article":
        return "https://zhuanlan.zhihu.com/p/%s" % oid
    if ty == "answer":
        qid = (o.get("question") or {}).get("id")
        return "https://www.zhihu.com/question/%s/answer/%s" % (qid, oid) if qid \
            else "https://www.zhihu.com/answer/%s" % oid
    if ty == "question":
        return "https://www.zhihu.com/question/%s" % oid
    if ty == "people":
        return "https://www.zhihu.com/people/%s" % (o.get("url_token") or oid)
    if ty == "column":
        return "https://www.zhihu.com/column/%s" % (o.get("url_token") or oid)
    if ty == "topic":
        return "https://www.zhihu.com/topic/%s" % oid
    return o.get("url") or ""


class Searcher:
    def __init__(self, cookie, sleep=0.9, retry=3):
        from zhihu_fetch import Zhihu
        self.z = Zhihu(cookie, sleep=sleep, retry=retry)
        self.sleep = sleep

    def page(self, q, t="general", offset=0, limit=20):
        params = {"t": t, "q": q, "correction": "1", "offset": str(offset),
                  "limit": str(limit), "lc_idx": str(offset), "show_all_topics": "0"}
        ref = "https://www.zhihu.com/search?type=content&q=" + quote(q)
        result = self.z._get(SEARCH, params, ref)
        if not isinstance(result.get("data"), list):
            raise RuntimeError("知乎搜索结果格式异常")
        return result

    def search(self, q, t="general", pages=1, limit=20):
        out, seen = [], set()
        for p in range(pages):
            j = self.page(q, t, offset=p * limit, limit=limit)
            if not j:
                break
            data = j.get("data") or []
            fresh = 0
            for it in data:
                if it.get("type") != "search_result":
                    continue          # 跳过 ai_zhida / 相关搜索等卡片
                o = it.get("object") or {}
                oid = str(o.get("id"))
                key = (o.get("type"), oid)
                if o.get("id") is None or key in seen:
                    continue
                seen.add(key)
                fresh += 1
                body = strip_tags(o.get("content"))
                out.append({
                    "type": o.get("type"),
                    "id": oid,
                    "title": strip_tags(o.get("title") or (o.get("question") or {}).get("title") or o.get("name")),
                    "author": ((o.get("author") or {}).get("name")),
                    "url": web_url(o),
                    "excerpt": strip_tags(o.get("excerpt") or o.get("description") or ""),
                    "content": body,
                    "chars": len(body),
                    "voteup": o.get("voteup_count"),
                    "comments": o.get("comment_count"),
                    "answer_count": o.get("answer_count"),
                    "follower_count": o.get("follower_count"),
                    "created": o.get("created_time") or o.get("created"),
                })
            print("  第 %d 页 %d 条（新增 %d）" % (p + 1, len(data), fresh))
            if len(data) < limit or fresh == 0:
                break
            if p + 1 < pages:
                time.sleep(self.sleep)
        return out


def write_md(query, res, path, min_chars=1000):
    """把搜索结果写成 Markdown：全量索引表 + 千字以上长文全文。"""
    total = sum(r["chars"] for r in res)
    longform = sorted([r for r in res if r["chars"] >= min_chars], key=lambda r: -(r["voteup"] or 0))
    esc = lambda s: (s or "").replace("|", "／").replace("\n", " ")

    L = ["# 知乎搜索：%s" % query, "",
         "- 命中 **%d** 条，正文合计 **%d** 字（%s 生成）" % (len(res), total, time.strftime("%Y-%m-%d")),
         "- 其中 ≥%d 字长文 **%d** 篇，全文见下" % (min_chars, len(longform)),
         "", "## 索引", "",
         "| # | 形式 | 赞同 | 评论 | 字数 | 标题 |", "|---|---|---|---|---|---|"]
    for i, r in enumerate(res, 1):
        L.append("| %d | %s | %s | %s | %d | [%s](%s) |" % (
            i, r["type"], r["voteup"] if r["voteup"] is not None else "-",
            r["comments"] if r["comments"] is not None else "-", r["chars"], esc(r["title"]), r["url"]))

    L += ["", "---", "", "## 长文全文", ""]
    for i, r in enumerate(longform, 1):
        tag = "（%s 赞）" % r["voteup"] if r["voteup"] is not None else ""
        L += ["### %d. %s%s" % (i, r["title"], tag), "",
              "- 形式：%s　赞同：%s　评论：%s　正文：%d 字" % (r["type"], r["voteup"], r["comments"], r["chars"]),
              "- 原文：%s" % r["url"]]
        if r.get("author"):
            L.append("- 作者：%s" % r["author"])
        L += ["", r["content"] or r["excerpt"], "", "---", ""]

    Path(path).write_text("\n".join(L), encoding="utf-8")
    return len(longform), total


def main():
    from scripts.zhihu import main as cli
    args = sys.argv[1:]
    if "--check" in args:
        args.remove("--check")
        return cli(["check", *args])
    if "--from-json" in args:
        args.remove("--from-json")
        return cli(["render", *args])
    return cli(["search", *args])


if __name__ == "__main__":
    sys.exit(main())
