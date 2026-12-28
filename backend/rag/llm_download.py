"""Downloads the language model: python -m rag.llm_download NAME DIRECTORY

The files come from Docker Hub, which stores them under their SHA-256. A download that
breaks off continues where it stopped. Uses only the standard library.
"""

import hashlib
import json
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Model:
    repository: str
    sha256: str
    size: int


MODELS = {
    "qwen3.5-4b": Model(
        "ai/qwen3.5",
        "00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4",
        2_740_937_888,
    ),
    "qwen3.5-2b": Model(
        "ai/qwen3.5",
        "aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223",
        1_280_835_840,
    ),
}
_BLOCK = 1024 * 1024
_ATTEMPTS = 5


def download(name: str, directory: Path) -> Path:
    model = MODELS[name]
    # The hash is in the name, so a new version of a model is not mistaken for the old one.
    target = directory / f"{name}-{model.sha256[:12]}.gguf"
    if target.is_file():
        return target
    directory.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".partial")
    for attempt in range(1, _ATTEMPTS + 1):
        try:
            _fetch(model, partial)
            break
        except OSError as error:
            print(f"The download broke off: {error}", flush=True)
            if attempt == _ATTEMPTS:
                raise SystemExit("Start the stack again to continue the download.") from error
    if _sha256(partial) != model.sha256:
        partial.unlink()
        raise SystemExit("The downloaded model does not match its checksum. Try again.")
    partial.replace(target)
    return target


def _fetch(model: Model, partial: Path) -> None:
    """Append what is still missing to the partial file."""
    done = partial.stat().st_size if partial.is_file() else 0
    if done >= model.size:
        return
    request = urllib.request.Request(
        f"https://registry-1.docker.io/v2/{model.repository}/blobs/sha256:{model.sha256}"
    )
    # "Unredirected", so the token is not passed on to the storage server.
    request.add_unredirected_header("Authorization", f"Bearer {_token(model.repository)}")
    request.add_header("Range", f"bytes={done}-")
    with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
        if response.status != 206:  # the server ignored the range and starts from 0
            done = 0
        with partial.open("ab" if done else "wb") as file:
            shown = -1
            while block := response.read(_BLOCK):
                file.write(block)
                done += len(block)
                if (percent := done * 100 // model.size) // 5 != shown:
                    shown = percent // 5
                    print(f"Downloading the language model: {percent}%", flush=True)
    if done < model.size:
        raise ConnectionError(f"got {done} of {model.size} bytes")


def _token(repository: str) -> str:
    """Docker Hub hands these to anyone. No account is needed."""
    url = (
        "https://auth.docker.io/token?service=registry.docker.io"
        f"&scope=repository:{repository}:pull"
    )
    with urllib.request.urlopen(url, timeout=60) as response:  # noqa: S310
        return str(json.load(response)["token"])


def _sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in MODELS:
        raise SystemExit(f"{__doc__}\nNAME is one of: {', '.join(MODELS)}")
    # The server gets a fixed name, whichever model was chosen.
    path = download(sys.argv[1], Path(sys.argv[2]))
    link = Path(sys.argv[2]) / "current.gguf"
    link.unlink(missing_ok=True)
    link.symlink_to(path.name)
    print(f"The language model is in {path}")
