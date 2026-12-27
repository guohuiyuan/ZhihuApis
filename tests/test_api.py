"""Offline HTTP tests for both legacy endpoints, using in-memory upstream pages."""
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from App import app
from zhihu_fetch import Zhihu


def page(rows, cursor=None):
    return {"data": rows, "paging": {"is_end": cursor is None,
            "next": f"https://www.zhihu.com/api?offset={cursor}" if cursor else None}}


class CommentTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def comments(self, kind, cid="42", cookie="d_c0=example"):
        response = self.client.post(f"/get_{kind}_all_comment",
                                    json={f"{kind}_id": cid, "cookies_str": cookie})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn(cookie, response.text)
        return response.json()

    @patch.object(Zhihu, "get_json")
    def test_article_preserves_inline_replies(self, get):
        get.side_effect = [
            page([{"id": 1, "child_comment_next_offset": "abc", "child_comments": [{"id": 2}]}]),
            page([{"id": "2"}, {"id": 3}]),
        ]
        result = self.comments("article")
        self.assertEqual(result["code"], 200)
        self.assertEqual([str(c["id"]) for c in result["data"][0]["child_comments"]], ["2", "3"])
        self.assertIn("/articles/42/", get.call_args_list[0].args[0])
        self.assertEqual(get.call_args.args[1]["offset"], "abc")

    @patch.object(Zhihu, "get_json")
    def test_answer_follows_cursor_once(self, get):
        root = {"id": 1, "child_comment_count": 1, "author": {"name": "甲"}}
        get.side_effect = [page([root], "next_2"), page([root, {"id": 3}]), page([{"id": 2}])]
        data = self.comments("answer")["data"]
        self.assertEqual(len(data), 2)
        self.assertEqual(data[0]["child_comments"], [{"id": 2}])
        self.assertEqual(data[0]["author"]["name"], "甲")
        self.assertIn("/answers/42/", get.call_args_list[0].args[0])
        self.assertEqual(get.call_args_list[1].args[1]["offset"], "next_2")

    @patch.object(Zhihu, "get_json")
    def test_broken_cursor_does_not_loop_or_report_success(self, get):
        get.return_value = page([{"id": 1}], "same")
        result = self.comments("article")
        self.assertEqual(result["code"], 400)
        self.assertIsNone(result["data"])
        self.assertEqual(get.call_count, 2)

    @patch.object(Zhihu, "get_json")
    def test_validation_precedes_network(self, get):
        self.assertEqual(self.comments("answer", cid="1/other")["code"], 400)
        self.assertEqual(self.comments("article", cookie="bad=example")["code"], 400)
        self.assertEqual(self.client.post("/get_answer_all_comment", json={}).json()["code"], 400)
        get.assert_not_called()


if __name__ == "__main__":
    unittest.main()
