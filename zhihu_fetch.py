"""知乎单篇内容抓取（回答 / 文章），复用 ZhihuApis 的签名逻辑。

用法：
    python zhihu_fetch.py https://www.zhihu.com/question/19591218/answer/2286480449
    python zhihu_fetch.py 2286480449 --comments        # 只给 answer_id 时默认按回答处理
    python zhihu_fetch.py https://zhuanlan.zhihu.com/p/685931722 --type article
    python zhihu_fetch.py 2286480449 --comments --limit-pages 20

Cookie 从 cookie.txt 读（整行复制浏览器 Cookie 头即可）。
"""
import html
import re
import sys
import time
from urllib.parse import parse_qs, urlparse

import requests

from utils.zhihu_utils import get_comment_headers, trans_cookies, get_x_zse_96

def to_text(h):
    t = re.sub(r"<br\s*/?>", "\n", h or "")
    t = re.sub(r"</p>", "\n", t)
    t = re.sub(r"<[^>]+>", "", t)
    return html.unescape(t).strip()


class Zhihu:
    def __init__(self, cookie, sleep=0.6, retry=4):
        self.ck = trans_cookies(cookie)
        self.sleep = sleep
        self.retry = max(1, retry)

    def _get(self, url, params, referer):
        return self.get_json(url, params, referer)

    def get_json(self, url, params, referer):
        """Only retry transient upstream failures. Never print request data."""
        for attempt in range(self.retry):
            headers = get_comment_headers()
            headers["referer"] = referer
            try:
                headers["x-zse-96"] = get_x_zse_96(url, params, self.ck["d_c0"])
            except Exception:
                raise RuntimeError("无法执行请求，请检查 Cookie、Node.js 和 npm 依赖") from None
            try:
                response = requests.get(url, headers=headers, cookies=self.ck, params=params,
                                        timeout=25, allow_redirects=False)
            except requests.RequestException:
                error = "连接知乎失败，请检查网络"
            else:
                status = response.status_code
                if status in (401, 403, 429) or 300 <= status < 400:
                    raise RuntimeError(f"知乎拒绝访问（HTTP {status}），请检查登录状态或稍后再试")
                if status == 200:
                    try:
                        data = response.json()
                    except ValueError:
                        raise RuntimeError("知乎未返回 JSON，请检查登录状态") from None
                    if isinstance(data, dict) and not data.get("error"):
                        return data
                    raise RuntimeError("知乎返回错误，请检查登录状态或稍后再试")
                error = f"知乎请求失败（HTTP {status}）"
                if status < 500:
                    break
            if attempt + 1 < self.retry:
                time.sleep(2 * (attempt + 1))
        raise RuntimeError(error)

    def check(self):
        data = self._get("https://www.zhihu.com/api/v4/me", {"include": "name,url_token"},
                         "https://www.zhihu.com/")
        if not data.get("name"):
            raise RuntimeError("未验证到知乎登录状态，请更新 Cookie")

    def answer(self, aid):
        j = self._get(f"https://www.zhihu.com/api/v4/answers/{aid}",
                      {"include": "content,excerpt,author,question,voteup_count,comment_count,created_time,updated_time"},
                      f"https://www.zhihu.com/answer/{aid}")
        if not j.get("id"):
            raise RuntimeError("回答主体获取失败")
        return j

    def article(self, pid):
        j = self._get(f"https://www.zhihu.com/api/v4/articles/{pid}",
                      {"include": "content,title,author,voteup_count,comment_count,created,updated"},
                      f"https://zhuanlan.zhihu.com/p/{pid}")
        if not j.get("id"):
            raise RuntimeError("文章主体获取失败")
        return j

    @staticmethod
    def _norm_v5(c):
        return {"id": str(c["id"]),
                "author": (c.get("author") or {}).get("name"),
                "author_id": c.get("member_id"),
                "content": c.get("content") or "",
                "like_count": c.get("like_count"),
                "child_comment_count": c.get("child_comment_count") or 0,
                "created_time": c.get("created_time"),
                "source": "v5"}

    @staticmethod
    def _norm_v4(c):
        member = (c.get("author") or {}).get("member") or {}
        return {"id": str(c["id"]),
                "author": member.get("name"),
                "author_id": member.get("id"),
                "content": c.get("content") or "",
                "like_count": c.get("vote_count"),
                "child_comment_count": None,   # v4 不返回子评论数，待探测
                "created_time": c.get("created_time"),
                "source": "v4"}

    def comments(self, kind, cid, max_pages=None, deep_child=True):
        """用 v5 游标获取根评论，回答另用 v4 补充，按 ID 合并。"""
        ref = f"https://www.zhihu.com/{'answer' if kind == 'answers' else 'p'}/{cid}"
        v5_url = f"https://www.zhihu.com/api/v4/comment_v5/{kind}/{cid}/root_comment"
        v4_url = f"https://www.zhihu.com/api/v4/{kind}/{cid}/comments"
        got, report, totals = {}, [], None

        for ob in ("score", "ts"):
            cursor, page, n, visited = "", 0, 0, set()
            while cursor not in visited:
                visited.add(cursor)
                j = self._get(v5_url, {"order_by": ob, "limit": "20", "offset": cursor}, ref)
                totals = j["paging"].get("totals", totals)
                for c in j["data"]:
                    k = str(c["id"])
                    if k not in got:
                        got[k] = self._norm_v5(c)
                        n += 1
                    else:  # 另一路拿到的同一 id，补上更可靠的子评论数
                        got[k]["child_comment_count"] = max(got[k].get("child_comment_count") or 0,
                                                            c.get("child_comment_count") or 0)
                page += 1
                if max_pages and page >= max_pages:
                    break
                if j["paging"]["is_end"]:
                    break
                nxt = self._cursor(j["paging"].get("next"))
                if not nxt or nxt == cursor:
                    break
                cursor = nxt
                time.sleep(self.sleep)
            report.append(f"v5/{ob} +{n}/{page}页")

        # The legacy comments endpoint exists for answers only (articles return 404).
        for order in (("normal", "ts") if kind == "answers" else ()):
            off, page, n, stall = 0, 0, 0, 0
            while off <= 1200:
                j = self._get(v4_url, {"order": order, "limit": "20", "offset": str(off)}, ref)
                fresh = 0
                for c in j["data"]:
                    # v4 flattens replies into the same list as top-level comments.
                    if c.get("reply_to_author") or c.get("is_delete"):
                        continue
                    k = str(c["id"])
                    if k not in got:
                        got[k] = self._norm_v4(c)
                        fresh += 1
                        n += 1
                stall = stall + 1 if fresh == 0 else 0
                page += 1
                if (max_pages and page >= max_pages) or stall >= 2 or (j.get("paging") or {}).get("is_end"):
                    break
                off += 20
                time.sleep(self.sleep)
            report.append(f"v4/{order} +{n}/{page}页")

        out = list(got.values())
        print("  各源新增: " + "，".join(report))
        if deep_child:
            replies = set()
            for i, c in enumerate(out, 1):
                if c.get("child_comment_count") == 0 or c["id"] in replies:
                    c["child_comments"] = []
                    continue
                sub = self._child(c["id"], ref)
                c["child_comments"] = sub
                c["child_comment_count"] = len(sub)
                replies.update(str(child["id"]) for child in sub)
                if i % 50 == 0:
                    print(f"    …{i}/{len(out)} 根评论，子评论累计 {len(replies)}", flush=True)
                time.sleep(self.sleep * 0.5)
            out = [c for c in out if c["id"] not in replies]
        return out, totals

    @staticmethod
    def _cursor(next_url):
        """知乎分页游标藏在 next 的 offset 里，形如 1227980887_10027308656_0，必须整串带回。"""
        if not next_url:
            return ""
        q = parse_qs(urlparse(next_url).query)
        return (q.get("offset") or [""])[0]

    def _child(self, cid, ref):
        url = f"https://www.zhihu.com/api/v4/comment_v5/comment/{cid}/child_comment"
        out, ids, cursor, stall = [], set(), "", 0
        while True:
            j = self._get(url, {"order_by": "score", "limit": "20", "offset": cursor}, ref)
            before = len(out)
            for c in j["data"]:
                key = str(c["id"])
                if key not in ids:
                    ids.add(key)
                    out.append(c)
            stall = stall + 1 if before == len(out) else 0
            if j["paging"]["is_end"] or stall >= 2:
                break
            nxt = self._cursor(j["paging"].get("next"))
            if not nxt or nxt == cursor:
                break
            cursor = nxt
            time.sleep(self.sleep * 0.6)
        return out


def main():
    from scripts.zhihu import main as cli
    return cli(["fetch", *sys.argv[1:]])


if __name__ == "__main__":
    sys.exit(main())
