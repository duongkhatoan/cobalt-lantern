import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace

from main import sync_files, to_markdown


class FakeFiles:
    def __init__(self):
        self.created = []
        self.deleted = []

    def create(self, *, file, purpose):
        self.created.append((file[0], purpose))
        return SimpleNamespace(id="new-file")

    def delete(self, file_id):
        self.deleted.append(file_id)


class FakeVectorFiles:
    def __init__(self):
        self.created = []
        self.deleted = []

    def create_and_poll(self, **kwargs):
        self.created.append(kwargs)
        return SimpleNamespace(status="completed")

    def delete(self, file_id, *, vector_store_id):
        self.deleted.append((file_id, vector_store_id))


class MainTests(unittest.TestCase):
    def test_markdown_keeps_headings_code_and_relative_links(self):
        article = {
            "title": "Example",
            "html_url": "https://support.optisigns.com/example",
            "body": '<nav>Navigation</nav><a href="#GettingStarted">Start</a>'
            '<h2 id="zendesk-id">Getting Started</h2>'
            '<a href="/hc/en-us/articles/123">Related</a>'
            '<pre><code>print("hello")</code></pre>',
        }
        result = to_markdown(article)
        self.assertIn("[Start](#getting-started)", result)
        self.assertIn("## Getting Started", result)
        self.assertIn("[Related](/hc/en-us/articles/123)", result)
        self.assertIn('```\nprint("hello")\n```', result)
        self.assertNotIn("Navigation", result)

    def test_markdown_preserves_named_targets_without_matching_headings(self):
        article = {
            "title": "Setup",
            "html_url": "https://support.optisigns.com/example",
            "body": '<a href="#Step1">Start here</a><a href="#Use%20Cases">Examples</a>'
            '<p><a name="Step1"></a>Connect your screen.</p>'
            '<p><a name="Use%20Cases"></a>Examples follow.</p>',
        }
        result = to_markdown(article)
        self.assertIn("[Start here](#Step1)", result)
        self.assertIn('<a id="Step1"></a>Connect your screen.', result)
        self.assertIn("[Examples](#Use%2520Cases)", result)
        self.assertIn('<a id="Use%20Cases"></a>Examples follow.', result)

    def test_sync_skips_same_hash_and_replaces_changed_article(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "2.md"
            path.write_text(
                "# Changed\n\nArticle URL: https://support.optisigns.com/example\n\nNew text.\n",
                encoding="utf-8",
            )
            vector_files = FakeVectorFiles()
            files_api = FakeFiles()
            client = SimpleNamespace(
                files=files_api,
                vector_stores=SimpleNamespace(files=vector_files),
            )
            existing = {
                "1": [SimpleNamespace(id="unchanged", attributes={"sha256": "same", "chunk_index": 1}, status="completed")],
                "2": [SimpleNamespace(id="old-file", attributes={"sha256": "old"}, status="completed")],
            }
            with redirect_stdout(io.StringIO()) as output:
                sync_files(
                    client,
                    "vs-test",
                    {"1": (path, "same"), "2": (path, "new")},
                    existing,
                )
            self.assertEqual(len(files_api.created), 1)
            self.assertEqual(vector_files.created[0]["attributes"]["article_id"], "2")
            self.assertEqual(vector_files.deleted, [("old-file", "vs-test")])
            self.assertEqual(files_api.deleted, ["old-file"])
            self.assertIn("added=0 updated=1 skipped=1", output.getvalue())

    def test_sync_replaces_stale_files_after_interrupted_update(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "2.md"
            path.write_text("# Changed\n\nArticle URL: https://example.com\n\nNew text.\n")
            vector_files = FakeVectorFiles()
            files_api = FakeFiles()
            client = SimpleNamespace(
                files=files_api,
                vector_stores=SimpleNamespace(files=vector_files),
            )
            existing = {"2": [
                SimpleNamespace(id="previous-new", attributes={"sha256": "new", "chunk_index": 1}, status="completed"),
                SimpleNamespace(id="old-file", attributes={"sha256": "old", "chunk_index": 1}, status="completed"),
            ]}
            with redirect_stdout(io.StringIO()) as output:
                sync_files(client, "vs-test", {"2": (path, "new")}, existing)
            self.assertEqual(len(files_api.created), 1)
            self.assertEqual(files_api.deleted, ["previous-new", "old-file"])
            self.assertIn("updated=1 skipped=0", output.getvalue())


if __name__ == "__main__":
    unittest.main()
