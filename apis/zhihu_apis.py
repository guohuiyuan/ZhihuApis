"""兼容原有 HTTP 服务的评论接口，保留知乎返回的原始评论字段。"""
import re

from zhihu_fetch import Zhihu


class ZhiHu_Apis:
    @staticmethod
    def _page(kind, resource_id, offset, cookie):
        if not re.fullmatch(r"[0-9]+", str(resource_id)):
            return False, "需要数字 ID", None
        if not isinstance(cookie, str) or "\r" in cookie or "\n" in cookie:
            return False, "Cookie 格式错误", None
        client = Zhihu(cookie)
        if not client.ck.get("d_c0"):
            return False, "Cookie 缺少 d_c0", None

        endpoint = "child_comment" if kind == "comment" else "root_comment"
        url = f"https://www.zhihu.com/api/v4/comment_v5/{kind}/{resource_id}/{endpoint}"
        params = {"order_by": "score", "limit": "20", "offset": offset}
        try:
            page = client.get_json(url, params, "https://www.zhihu.com/")
            if not isinstance(page.get("data"), list) or not isinstance(page.get("paging"), dict):
                return False, "评论数据格式异常", None
            return True, "成功", page
        except RuntimeError as exc:
            return False, str(exc), None
        except Exception:
            # Do not echo JavaScript exceptions or headers to API clients.
            return False, "获取评论失败，请检查运行环境", None

    @staticmethod
    def _collect(page_fn, resource_id, offset, cookie):
        comments, visited = {}, set()
        while offset not in visited:
            visited.add(offset)
            ok, message, page = page_fn(resource_id, offset, cookie)
            if not ok:
                return False, message, list(comments.values())
            for item in page["data"]:
                if not isinstance(item, dict) or "id" not in item:
                    return False, "评论缺少 ID", list(comments.values())
                comments.setdefault(str(item["id"]), item)
            if page["paging"].get("is_end"):
                return True, "成功", list(comments.values())
            offset = Zhihu._cursor(page["paging"].get("next"))
            if not offset:
                break
        return False, "评论分页游标缺失或重复", list(comments.values())

    def get_article_outer_comment(self, id, offset, cookies_str):
        return self._page("articles", id, offset, cookies_str)

    def get_answer_outer_comment(self, id, offset, cookies_str):
        return self._page("answers", id, offset, cookies_str)

    def get_article_inner_comment(self, commentid, offset, cookies_str):
        return self._page("comment", commentid, offset, cookies_str)

    def get_answer_inner_comment(self, commentid, offset, cookies_str):
        return self._page("comment", commentid, offset, cookies_str)

    def get_article_all_outer_comment(self, id, cookies_str):
        return self._collect(self.get_article_outer_comment, id, "", cookies_str)

    def get_answer_all_outer_comment(self, id, cookies_str):
        return self._collect(self.get_answer_outer_comment, id, "", cookies_str)

    def get_article_all_inner_comment(self, commentid, offset, cookies_str):
        return self._collect(self.get_article_inner_comment, commentid, offset, cookies_str)

    def get_answer_all_inner_comment(self, commentid, cookies_str):
        return self._collect(self.get_answer_inner_comment, commentid, "", cookies_str)

    def get_article_all_comment(self, id, cookies_str):
        ok, message, comments = self.get_article_all_outer_comment(id, cookies_str)
        if ok:
            for item in comments:
                offset = item.get("child_comment_next_offset")
                if offset is None:
                    continue
                ok, message, more = self.get_article_all_inner_comment(item["id"], offset, cookies_str)
                if not ok:
                    break
                # Article pages can include the first replies inline.
                replies = (item.get("child_comments") or []) + more
                item["child_comments"] = list({str(c["id"]): c for c in replies}.values())
        return ok, message, comments

    def get_answer_all_comment(self, id, cookies_str):
        ok, message, comments = self.get_answer_all_outer_comment(id, cookies_str)
        if ok:
            for item in comments:
                if item.get("child_comment_count"):
                    ok, message, replies = self.get_answer_all_inner_comment(item["id"], cookies_str)
                    if not ok:
                        break
                    item["child_comments"] = replies
        return ok, message, comments
