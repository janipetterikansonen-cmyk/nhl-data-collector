import unittest
from audit_github_contents_calls import blob_id, check, covered

class ReviewGateTests(unittest.TestCase):
    def assert_hold(self, text):
        self.assertTrue(check("scripts/new.py", text.encode(), {}))

    def test_literal_endpoint(self):
        self.assert_hold('url = "/contents/file"')
    def test_github_host(self):
        self.assert_hold('url = "https://api.github.com"')
    def test_env_api_url(self):
        self.assert_hold('url = os.getenv("GITHUB_API_URL")')
    def test_cli_shell(self):
        self.assert_hold('gh api --method PUT repos/x/y/contents/path')
    def test_cli_list(self):
        self.assert_hold('subprocess.run(["gh", "api", "-X", "PUT"])')
    def test_sdk_write(self):
        self.assert_hold('repo.update_file(path, message, content, sha)')
    def test_connector_write(self):
        self.assert_hold('github_create_file(...)')
    def test_read_only_raw_also_requires_review(self):
        self.assert_hold('result = repo.get_contents(path)')
    def test_helper_use_is_allowed(self):
        self.assertFalse(check("scripts/new.py", b'from github_safe_contents import GitHub', {}))
    def test_git_push_outside_contents_scope(self):
        self.assertFalse(check("scripts/new.py", b'git push origin HEAD:main', {}))
    def test_reviewed_exact_bytes(self):
        old = b'url = "/contents/file"'
        self.assertFalse(check("scripts/reader.py", old, {"scripts/reader.py": blob_id(old)}))
    def test_modified_reviewed_bytes(self):
        old = b'url = "/contents/file"'
        self.assertTrue(check("scripts/reader.py", old+b'\nwrite()', {"scripts/reader.py": blob_id(old)}))
    def test_data_excluded(self):
        self.assertFalse(covered("data/example.py"))
    def test_non_utf8_fails_closed(self):
        self.assertTrue(check("scripts/new.py", b'\xff', {}))

if __name__ == "__main__":
    unittest.main(verbosity=2)
