from unittest import TestCase
from unittest.mock import patch

from engines.local_models import local_model_path


class LocalModelTests(TestCase):
    def test_cold_cache_provisions_default_embedding_model(self):
        with (
            patch("engines.local_models.try_to_load_from_cache", return_value=None),
            patch("huggingface_hub.snapshot_download", return_value="cached-embedding-snapshot") as download,
            patch("engines.local_models.Path.is_file", return_value=True),
        ):
            folder = local_model_path(
                "all-MiniLM-L6-v2", "EMBEDDING_MODEL",
                default_namespace="sentence-transformers", cache_dir="test-hf-cache",
            )
        self.assertEqual(folder, "cached-embedding-snapshot")
        self.assertEqual(download.call_args.kwargs["repo_id"], "sentence-transformers/all-MiniLM-L6-v2")
        self.assertEqual(download.call_args.kwargs["cache_dir"], "test-hf-cache")
        self.assertIs(download.call_args.kwargs["token"], False)

    def test_uncached_custom_model_stays_local_only(self):
        with (
            patch("engines.local_models.try_to_load_from_cache", return_value=None),
            patch("huggingface_hub.snapshot_download") as download,
        ):
            with self.assertRaisesRegex(ValueError, "local model folder"):
                local_model_path("custom/model", "EMBEDDING_MODEL")
        download.assert_not_called()
