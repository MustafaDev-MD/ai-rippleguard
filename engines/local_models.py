from pathlib import Path

import huggingface_hub
from huggingface_hub import try_to_load_from_cache
from huggingface_hub.errors import HFValidationError, HfHubHTTPError, OfflineModeIsEnabled


# Download only the files needed for server-side inference.
_QWEN_FILES = (
    "config.json", "model.safetensors", "generation_config.json",
    "tokenizer.json", "tokenizer_config.json", "merges.txt", "vocab.json",
)
_DEFAULT_SNAPSHOTS = {
    "sentence-transformers/all-MiniLM-L6-v2": (
        "1110a243fdf4706b3f48f1d95db1a4f5529b4d41",
        (
            "config.json", "model.safetensors", "modules.json", "1_Pooling/config.json",
            "config_sentence_transformers.json", "sentence_bert_config.json",
            "special_tokens_map.json", "tokenizer.json", "tokenizer_config.json", "vocab.txt",
        ),
    ),
    "Qwen/Qwen2.5-0.5B-Instruct": (
        "7ae557604adf67be50417f59c2c2f167def9a775", _QWEN_FILES,
    ),
    "Qwen/Qwen2.5-1.5B-Instruct": (
        "989aa7980e4cf806f80c7fef2b1adb7bc71aa306", _QWEN_FILES,
    ),
}


class LocalModelError(ValueError):
    """Model files could not be located or provisioned on the app server."""


def local_model_path(
    model: str, setting: str, *, default_namespace: str | None = None, cache_dir: str | None = None
) -> str:
    folder = Path(model).expanduser()
    if folder.is_dir():
        return str(folder.resolve())

    repo_id = f"{default_namespace}/{model}" if default_namespace and "/" not in model else model
    if repo_id in _DEFAULT_SNAPSHOTS:
        revision, files = _DEFAULT_SNAPSHOTS[repo_id]
        config_file = try_to_load_from_cache(repo_id, "config.json", revision=revision, cache_dir=cache_dir)
        if isinstance(config_file, str):
            folder = Path(config_file).parent
            if all((folder / filename).is_file() for filename in files):
                return str(folder)
        try:
            folder = Path(huggingface_hub.snapshot_download(
                repo_id=repo_id, revision=revision, cache_dir=cache_dir,
                allow_patterns=list(files), token=False, max_workers=2,
            ))
            if all((folder / filename).is_file() for filename in files):
                return str(folder)
            raise OSError("Incomplete model snapshot")
        except (OSError, HfHubHTTPError, OfflineModeIsEnabled, RuntimeError) as error:
            raise LocalModelError(
                f"The server could not prepare {model!r}. Retry in a moment, or set {setting} "
                "to a local model folder if downloads are unavailable."
            ) from error

    try:
        config_file = try_to_load_from_cache(repo_id, "config.json", cache_dir=cache_dir)
    except HFValidationError:
        config_file = None
    if isinstance(config_file, str):
        return str(Path(config_file).parent)

    raise LocalModelError(
        f"Local weights for {model!r} are missing. Set {setting} to a local model folder "
        "or place the weights in the Hugging Face cache."
    )
