import base64
import unittest
from github_safe_contents import ApiFailure, GitHub, Hold, git_sha, sha256, LIMIT

PATH = "data/audit/test.txt"
BRANCH = "audit/test"
OLD = b"original\n"
NEW = b"new\n"
OTHER = b"other writer\n"


class Remote:
    def __init__(self, data=None):
        self.data = data
        self.calls = []
        self.puts = []
        self.before_put = None
        self.after_put = None
        self.fail_put = None
        self.fail_get = None
        self.bad_sha = False
        self.bad_write_response = False
        self.valid_ref = True

    def __call__(self, method, url, payload=None):
        self.calls.append((method, url))
        if "/git/ref/heads/" in url:
            if not self.valid_ref:
                raise ApiFailure(404)
            return 200, {"ref": "refs/heads/" + BRANCH, "object":{"sha":"a"*40}}
        if method == "GET":
            if self.fail_get:
                raise ApiFailure(self.fail_get)
            if self.data is None:
                raise ApiFailure(404)
            return 200, {"type":"file", "path":PATH, "size":len(self.data),
                         "sha": "0"*40 if self.bad_sha else git_sha(self.data),
                         "encoding":"base64", "content":base64.b64encode(self.data).decode()}
        assert method == "PUT"
        self.puts.append(payload)
        if self.before_put:
            self.data = self.before_put
        if self.fail_put:
            raise ApiFailure(self.fail_put)
        if self.data is None:
            if "sha" in payload:
                raise ApiFailure(409)
            code = 201
        else:
            if "sha" not in payload:
                raise ApiFailure(422)
            if payload["sha"] != git_sha(self.data):
                raise ApiFailure(409)
            code = 200
        self.data = base64.b64decode(payload["content"])
        result = {"content": {"sha":git_sha(self.data)}}
        if self.bad_write_response:
            result = {"content":None}
        if self.after_put is not None:
            self.data = self.after_put
        return code, result


class Tests(unittest.TestCase):
    def client(self, data=None):
        self.remote = Remote(data)
        return GitHub("owner/repo", BRANCH, "fake-token", self.remote)

    def test_create_and_digest(self):
        c = self.client()
        r = c.write(PATH, NEW)
        self.assertEqual(r["outcome"], "CREATED")
        self.assertEqual(r["sha256"], sha256(NEW))
        self.assertEqual(self.remote.data, NEW)
        self.assertNotIn("sha", self.remote.puts[0])
        self.assertEqual([x[0] for x in self.remote.calls],["GET","GET","PUT","GET"])

    def test_same_bytes_are_noop(self):
        c = self.client(NEW)
        self.assertEqual(c.write(PATH,NEW)["outcome"],"UNCHANGED")
        self.assertEqual(self.remote.puts,[])

    def test_existing_without_sha_is_blocked(self):
        c = self.client(OLD)
        with self.assertRaises(Hold): c.write(PATH,NEW)
        self.assertEqual(self.remote.puts,[])
        self.assertEqual(self.remote.data,OLD)

    def test_update_passes_verified_blob_sha(self):
        c = self.client(OLD)
        r = c.write(PATH,NEW,expected_sha=git_sha(OLD))
        self.assertEqual(r["outcome"],"UPDATED")
        self.assertEqual(self.remote.puts[0]["sha"],git_sha(OLD))
        self.assertEqual(self.remote.data,NEW)
        self.assertEqual([x[0] for x in self.remote.calls],["GET","PUT","GET"])

    def test_stale_sha_blocks_update(self):
        c = self.client(OTHER)
        with self.assertRaises(Hold): c.write(PATH,NEW,expected_sha=git_sha(OLD))
        self.assertEqual(self.remote.puts,[])
        self.assertEqual(self.remote.data,OTHER)

    def test_deleted_expected_file_not_recreated(self):
        c = self.client()
        with self.assertRaises(Hold): c.write(PATH,NEW,expected_sha=git_sha(OLD))
        self.assertEqual(self.remote.puts,[])

    def test_concurrent_create_422_different(self):
        c = self.client()
        self.remote.before_put = OTHER
        with self.assertRaises(Hold): c.write(PATH,NEW)
        self.assertEqual(len(self.remote.puts),1)
        self.assertEqual(self.remote.data,OTHER)

    def test_concurrent_create_422_identical_verified(self):
        c = self.client()
        self.remote.before_put = NEW
        r = c.write(PATH,NEW)
        self.assertEqual(r["outcome"],"VERIFIED_AFTER_WRITE_ERROR")
        self.assertEqual(r["write_status"],422)
        self.assertEqual(len(self.remote.puts),1)

    def test_concurrent_edit_409(self):
        c = self.client(OLD)
        self.remote.before_put = OTHER
        with self.assertRaises(Hold): c.write(PATH,NEW,expected_sha=git_sha(OLD))
        self.assertEqual(len(self.remote.puts),1)
        self.assertEqual(self.remote.data,OTHER)

    def test_422_other_validation_does_not_retry(self):
        c = self.client(OLD)
        self.remote.fail_put = 422
        with self.assertRaises(Hold): c.write(PATH,NEW,expected_sha=git_sha(OLD))
        self.assertEqual(len(self.remote.puts),1)
        self.assertEqual(self.remote.data,OLD)

    def test_ambiguous_transport_success_verifies(self):
        c = self.client(OLD)
        def transport(method,url,payload=None):
            if method == "PUT":
                self.remote.puts.append(payload)
                self.remote.data = NEW
                raise ApiFailure(None)
            return self.remote(method,url,payload)
        c.transport=transport
        self.assertEqual(c.write(PATH,NEW,expected_sha=git_sha(OLD))["outcome"],
                         "VERIFIED_AFTER_WRITE_ERROR")
        self.assertEqual(len(self.remote.puts),1)

    def test_ambiguous_transport_failure_stops(self):
        c = self.client(OLD)
        def transport(method,url,payload=None):
            if method == "PUT":
                self.remote.puts.append(payload)
                raise ApiFailure(None)
            return self.remote(method,url,payload)
        c.transport=transport
        with self.assertRaises(Hold): c.write(PATH,NEW,expected_sha=git_sha(OLD))
        self.assertEqual(len(self.remote.puts),1)
        self.assertEqual(self.remote.data,OLD)

    def test_corrupt_content_sha_stops(self):
        c = self.client(OLD)
        self.remote.bad_sha=True
        with self.assertRaises(Hold): c.write(PATH,NEW,expected_sha=git_sha(OLD))
        self.assertEqual(self.remote.puts,[])

    def test_unauthorized_read_stops(self):
        c = self.client()
        self.remote.fail_get=403
        with self.assertRaises(Hold): c.write(PATH,NEW)
        self.assertEqual(self.remote.puts,[])

    def test_missing_ref_stops(self):
        c = self.client()
        self.remote.valid_ref=False
        with self.assertRaises(Hold): c.write(PATH,NEW)
        self.assertEqual(self.remote.puts,[])

    def test_post_write_race_stops_without_rollback(self):
        c = self.client(OLD)
        self.remote.after_put=OTHER
        with self.assertRaises(Hold): c.write(PATH,NEW,expected_sha=git_sha(OLD))
        self.assertEqual(len(self.remote.puts),1)
        self.assertEqual(self.remote.data,OTHER)

    def test_malformed_write_response_stops(self):
        c = self.client(OLD)
        self.remote.bad_write_response=True
        with self.assertRaises(Hold): c.write(PATH,NEW,expected_sha=git_sha(OLD))
        self.assertEqual(len(self.remote.puts),1)

    def test_oversized_candidate_stops(self):
        c=self.client()
        with self.assertRaises(Hold): c.write(PATH,b"a"*(LIMIT+1))
        self.assertFalse(self.remote.calls)

    def test_bad_path_stops(self):
        c=self.client()
        with self.assertRaises(ValueError): c.write("../test.txt", NEW)
        self.assertFalse(self.remote.calls)


if __name__ == "__main__":
    unittest.main(verbosity=2)
