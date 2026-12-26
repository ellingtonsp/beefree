"""Runs the receiver and the MCP server as they really run, on made-up data in a temporary folder."""
import json
import os
import pathlib
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
import uuid

HERE = pathlib.Path(__file__).parent
PORT = "18462"
OWNER = "owner@example.com"


def report(id, **changes):
    r = {
        "id": id, "start": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "build": "2", "engine": "Parakeet", "speechSeconds": 61.5,
        "lines": 9, "speakers": 2, "mediaVoices": 1, "todos": 0, "guessedMedia": False, "isMedia": False, "rating": "wrong",
        "reasons": ["media"], "demo": False,
    }
    return {**r, **changes}


EXAMPLE = {"title": "zebra", "summary": "zebra", "todos": ["zebra"], "lines": [{"speaker": "Me", "text": "zebra", "media": False}]}


class Evals(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.env = {**os.environ, "FREEBEE_EVALS_HOME": self.dir.name, "FREEBEE_EVALS_PORT": PORT, "FREEBEE_EVALS_OWNER": OWNER}
        self.server = subprocess.Popen([sys.executable, HERE / "server.py"], env=self.env, stdout=subprocess.PIPE, text=True)
        self.server.stdout.readline()
        for _ in range(50):
            try:
                if self.send("GET", None, path="/health") == 204:
                    break
            except urllib.error.URLError:
                time.sleep(0.1)

    def tearDown(self):
        self.server.terminate()
        self.server.wait()
        self.server.stdout.close()
        self.dir.cleanup()

    def send(self, method, id, body=None, login=OWNER, path=None):
        headers = {"Tailscale-User-Login": login} if login else {}
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(f"http://127.0.0.1:{PORT}{path or '/eval/' + id}", data, headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status
        except urllib.error.HTTPError as error:
            error.close()
            return error.code

    def token(self, name, *scopes, days=None):
        args = [a for scope in scopes for a in ("--scope", scope)] + (["--days", str(days)] if days else [])
        return self.cli("create", name, *args).stdout.strip()

    def cli(self, *args):
        return subprocess.run([sys.executable, HERE / "tokens.py", *args], env=self.env, capture_output=True, text=True)

    def rpc(self, method, params=None, token=None, **headers):
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}).encode()
        if token:
            headers["Authorization"] = "Bearer " + token
        request = urllib.request.Request(f"http://127.0.0.1:{PORT}/mcp", body, headers, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as error:
            error.close()
            return error.code, None

    def tools(self, token):
        return [t["name"] for t in self.rpc("tools/list", token=token)[1]["result"]["tools"]]

    def mcp(self, tool, use=None, **args):
        if not use:
            self.full = getattr(self, "full", None) or self.token("full", "summary:read", "ratings:read", "examples:read")
        result = self.rpc("tools/call", {"name": tool, "arguments": args}, use or self.full)[1]["result"]
        return result["isError"], result["content"][0]["text"]

    def stored(self):
        return b"".join(p.read_bytes() for p in pathlib.Path(self.dir.name).iterdir())

    def test_only_the_owner_may_send(self):
        id = str(uuid.uuid4())
        self.assertEqual(self.send("PUT", id, report(id), login=None), 403)
        self.assertEqual(self.send("PUT", id, report(id), login="other@example.com"), 403)
        self.assertEqual(self.send("DELETE", id, login=None), 403)
        self.assertEqual(self.send("GET", id), 404)
        self.assertIn('"total": 0', self.mcp("eval_list")[1])

    def test_scores_have_no_words(self):
        quiet, shared = str(uuid.uuid4()), str(uuid.uuid4())
        self.assertEqual(self.send("PUT", quiet, report(quiet, sneaky="zebra", reasons=["media", "zebra"])), 204)
        self.assertNotIn(b"zebra", self.stored())
        self.assertEqual(self.send("PUT", shared, report(shared, build="3", rating="right", reasons=[], example=EXAMPLE)), 204)
        for tool in ("eval_summary", "eval_list"):
            self.assertNotIn("zebra", self.mcp(tool)[1])
        failed, text = self.mcp("eval_example", id=quiet)
        self.assertTrue(failed)
        self.assertNotIn("zebra", text)
        self.assertIn("zebra", self.mcp("eval_example", id=shared)[1])
        score = json.loads(self.mcp("eval_summary")[1])
        self.assertEqual((score["rated"], score["percent_right"], score["tv_or_media"]["missed"]), (2, 50, 1))
        self.assertEqual(list(score["by_build"]), ["2", "3"])

    def test_unsharing_and_deleting_remove_the_words(self):
        id = str(uuid.uuid4())
        self.send("PUT", id, report(id, example=EXAMPLE))
        self.assertIn(b"zebra", self.stored())
        self.send("PUT", id, report(id))
        self.assertNotIn(b"zebra", self.stored())
        self.send("PUT", id, report(id, example=EXAMPLE))
        self.assertEqual(self.send("DELETE", id), 204)
        self.assertNotIn(b"zebra", self.stored())

    def test_demo_and_bad_reports_stay_out(self):
        id = str(uuid.uuid4())
        self.send("PUT", id, report(id, demo=True))
        self.assertIn('"rated": 0', self.mcp("eval_summary")[1])
        self.assertIn('"rated": 1', self.mcp("eval_summary", demo=True)[1])
        other = str(uuid.uuid4())
        for bad in (report(id), report(other, rating="great"), report(other, start="zebra"), report(other, lines="zebra"), [1]):
            self.assertEqual(self.send("PUT", other, bad), 400)

    def test_a_token_reaches_only_its_scopes(self):
        id = str(uuid.uuid4())
        self.send("PUT", id, report(id, example=EXAMPLE))
        scores = self.token("scores", "summary:read")
        both = self.token("both", "summary:read", "ratings:read")
        self.assertEqual(self.tools(scores), ["eval_summary"])
        self.assertEqual(self.tools(both), ["eval_summary", "eval_list"])
        self.assertFalse(self.mcp("eval_summary", use=scores)[0])
        for token, tool, args in ((scores, "eval_list", {}), (scores, "eval_example", {"id": id}), (both, "eval_example", {"id": id})):
            failed, text = self.mcp(tool, use=token, **args)
            self.assertTrue(failed)
            self.assertNotIn("zebra", text)
        self.assertIn("zebra", self.mcp("eval_example", use=self.token("words", "examples:read"), id=id)[1])

    def test_no_way_in_without_a_good_token(self):
        token = self.token("mine", "summary:read", days=1)
        self.assertEqual(self.rpc("tools/list", token=token)[0], 200)
        self.assertEqual(self.rpc("tools/list")[0], 401)
        self.assertEqual(self.rpc("tools/list", token=token + "x")[0], 401)
        self.assertEqual(self.rpc("tools/list", **{"Tailscale-User-Login": OWNER})[0], 401)
        self.assertEqual(self.rpc("tools/list", token=token, Origin="https://example.com")[0], 403)
        # An MCP token can't send or delete ratings.
        id = str(uuid.uuid4())
        self.assertEqual(self.send("PUT", id, report(id), login=None), 403)
        db = sqlite3.connect(os.path.join(self.dir.name, "evals.db"))
        with db:
            db.execute("update tokens set expires=? where name='mine'", (time.time() - 1,))
        db.close()
        self.assertEqual(self.rpc("tools/list", token=token)[0], 401)
        other = self.token("other", "summary:read")
        self.assertNotIn(other.encode(), self.stored())
        self.assertNotIn(other, self.cli("list").stdout)
        self.cli("revoke", "other")
        self.assertEqual(self.rpc("tools/list", token=other)[0], 401)
        self.assertNotEqual(self.cli("create", "bad", "--scope", "everything").returncode, 0)

    def test_saving_a_token_keeps_the_rest_of_the_file(self):
        path = os.path.join(self.dir.name, "env")
        pathlib.Path(path).write_text("A=1\nFREEBEE_EVALS_TOKEN=old\nB=2\n")
        out = self.cli("create", "saved", "--scope", "summary:read", "--env-file", path).stdout
        lines = pathlib.Path(path).read_text().splitlines()
        token = lines[-1].split("=", 1)[1]
        self.assertEqual(lines[:-1], ["A=1", "B=2"])
        self.assertNotIn(token, out)
        self.assertEqual(os.stat(path).st_mode & 0o077, 0)
        self.assertEqual(self.tools(token), ["eval_summary"])

    def test_files_are_private(self):
        self.assertEqual(os.stat(os.path.join(self.dir.name, "evals.db")).st_mode & 0o077, 0)


if __name__ == "__main__":
    unittest.main()
