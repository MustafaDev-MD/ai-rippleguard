from pathlib import Path

from huggingface_hub import try_to_load_from_cache
from huggingface_hub.errors import HFValidationError


def local_model_path(
    model: str, setting: str, *, default_namespace: str | None = None, cache_dir: str | None = None
) -> str:
    folder = Path(model).expanduser()
    if folder.is_dir():
        return str(folder.resolve())

    repo_id = f"{default_namespace}/{model}" if default_namespace and "/" not in model else model
    try:
        config_file = try_to_load_from_cache(repo_id, "config.json", cache_dir=cache_dir)
    except HFValidationError:
        config_file = None
    if isinstance(config_file, str):
        return str(Path(config_file).parent)

    raise ValueError(
        f"Local weights for {model!r} are missing. Set {setting} to a local model folder "
        "or place the weights in the Hugging Face cache."
    )
