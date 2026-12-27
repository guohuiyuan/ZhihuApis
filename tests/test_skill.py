import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch, Mock

from scripts import zhihu
from zhihu_fetch import Zhihu
from utils.zhihu_utils import trans_cookies


class SkillTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.cookie = self.work / "session.txt"
        self.cookie.write_text("key=1;d_c0=fake==", encoding="utf-8-sig")
        env = patch.dict(os.environ, ZHIHU_COOKIE_FILE=str(self.cookie))
        env.start()
        self.addCleanup(env.stop)

    def invoke(self, *args):
        log = io.StringIO()
        with redirect_stderr(log), redirect_stdout(log):
            code = zhihu.main(list(map(str, args)))
        self.assertNotIn("fake==", log.getvalue())
        return code, log.getvalue()

    def test_target(self):
        self.assertEqual(zhihu.parse_target("https://www.zhihu.com/question/1/answer/23?x=9"), ("answer", "23"))
        self.assertEqual(zhihu.parse_target("https://zhuanlan.zhihu.com/p/45/"), ("article", "45"))
        self.assertEqual(zhihu.parse_target("23", "article"), ("article", "23"))
        for invalid in ("https://www.zhihu.com/question/12", "https://example.org/answer/12", "not123"):
            with self.assertRaises(ValueError):
                zhihu.parse_target(invalid)

    def test_local_cookie_and_override(self):
        self.assertEqual(trans_cookies(zhihu.read_cookie(None))["d_c0"], "fake==")
        invalid = self.work / "invalid"
        invalid.write_text("session=fake==", encoding="utf-8")
        self.assertNotEqual(self.invoke("check", "--cookie-file", invalid)[0], 0)

    @patch("zhihu_fetch.get_x_zse_96", return_value="test")
    @patch("zhihu_fetch.requests.get")
    def test_http_failure_is_not_an_empty_search(self, get, _):
        get.return_value = Mock(status_code=403, text="fake==")
        out = self.work / "data.json"
        code, log = self.invoke("search", "测试", "--out", out)
        self.assertNotEqual(code, 0)
        self.assertIn("403", log)
        self.assertFalse(out.exists())
        get.assert_called_once()
        self.assertFalse(get.call_args.kwargs["allow_redirects"])

    @patch.object(Zhihu, "_get")
    def test_search_and_offline_render(self, get):
        row = {"type": "search_result", "object": {"type": "answer", "id": 2,
               "question": {"title": "甲|乙", "id": 1}, "content": "<p>中文&amp;正文</p>"}}
        get.side_effect = [{"data": [{"type": "ad"}, row]}, {"data": [row]}]
        out = self.work / "子目录" / "data.json"
        status, log = self.invoke("search", "示例", "--out", out, "--pages", 2, "--limit", 2,
                                  "--sleep", 0, "--md", "--min-chars", 100)
        self.assertEqual(status, 0, log)
        data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["results"][0]["content"], "中文&正文")
        index = out.with_suffix(".md").read_text(encoding="utf-8")
        self.assertIn("甲／乙", index)
        self.assertNotIn("中文&正文", index)
        self.assertEqual(get.call_args.args[1]["offset"], "2")
        # No site-packages, credentials or project working directory for rendering.
        result = subprocess.run([sys.executable, "-S", str(zhihu.ROOT / "scripts/zhihu.py"),
                                 "render", str(out), "--min-chars", "1", "--md", "文档.md"],
                                cwd=self.work, capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("中文&正文", (self.work / "文档.md").read_text(encoding="utf-8"))

    @patch.object(Zhihu, "_get")
    def test_article_and_replies(self, get):
        page = {"data": [{"id": 10, "child_comment_count": 1}], "paging": {"is_end": True, "totals": 2}}
        get.side_effect = [{"id": 1, "title": "文章", "content": "<p>文字</p>"}, page, page,
                           {"data": [{"id": 11}, {"id": "11"}], "paging": {"is_end": True}}]
        code, log = self.invoke("fetch", "https://zhuanlan.zhihu.com/p/1?tracking=secret",
                                "--comments", "--sleep", 0, "--out", self.work / "post")
        self.assertEqual(code, 0, log)
        body = (self.work / "post.md").read_text(encoding="utf-8")
        self.assertIn("文字", body)
        self.assertNotIn("secret", body)
        data = json.loads((self.work / "post_comments.json").read_text(encoding="utf-8"))
        self.assertEqual(data["stats"]["total"], 2)
        self.assertEqual(len(data["comments"][0]["child_comments"]), 1)

    @patch.object(Zhihu, "_get")
    def test_flat_replies_are_not_counted_as_roots(self, get):
        root = {"data": [{"id": 1, "child_comment_count": 1}], "paging": {"is_end": True}}
        flat = {"data": [{"id": 1}, {"id": 2}, {"id": 3, "reply_to_author": {"name": "a"}}],
                "paging": {"is_end": True}}
        get.side_effect = [root, root, flat, flat, {"data": [{"id": 2}], "paging": {"is_end": True}}]
        with redirect_stdout(io.StringIO()):
            comments, _ = Zhihu("d_c0=fake==", sleep=0).comments("answers", "9")
        self.assertEqual([r["id"] for r in comments], ["1"])
        self.assertEqual(comments[0]["child_comments"][0]["id"], 2)


if __name__ == "__main__":
    unittest.main()
