"""Downloads the embedding model: python -m rag.model_download DIRECTORY

Uses only the standard library, so the Docker build can run it before the
application's dependencies are installed.
"""

import hashlib
import sys
import urllib.request
from pathlib import Path

# EmbeddingGemma 300M as published for ONNX, with weights compressed to 4 bits (ADR 0013).
# The address names one commit, so the files behind it cannot change.
URL = (
    "https://huggingface.co/onnx-community/embeddinggemma-300m-ONNX/resolve/"
    "5090578d9565bb06545b4552f76e6bc2c93e4a66/"
)
# Path and SHA-256. The model looks for its weights under exactly this name.
FILES = {
    "tokenizer.json": "4dda02faaf32bc91031dc8c88457ac272b00c1016cc679757d1c441b248b9c47",
    "onnx/model_q4.onnx": "ad1dfee81a70f7944b9b9d1cc6e48075b832881cf33fab2f2b248be78f3f0043",
    "onnx/model_q4.onnx_data": "599962c3143b040de2dd05e5975be3e9091dd067cacc6a8f7186e3203bab9e02",
}
_BLOCK = 1024 * 1024
_ATTEMPTS = 5


def download(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for path, sha256 in FILES.items():
        target = directory / Path(path).name
        # An older model can have left a file with the same name.
        if target.is_file() and _sha256(target) == sha256:
            continue
        # Written under another name first, so an interrupted run is not mistaken for a
        # finished one.
        partial = directory / f"{target.name}.{sha256[:12]}.partial"
        for attempt in range(1, _ATTEMPTS + 1):
            try:
                _fetch(URL + path, partial)
                break
            except OSError as error:
                print(f"The download broke off: {error}", flush=True)
                if attempt == _ATTEMPTS:
                    raise SystemExit("Run this again to continue the download.") from error
        if _sha256(partial) != sha256:
            partial.unlink()
            raise SystemExit(f"{target.name} does not match its checksum. Try again.")
        partial.replace(target)


def _fetch(url: str, partial: Path) -> None:
    """Append what is still missing to the partial file."""
    done = partial.stat().st_size if partial.is_file() else 0
    headers = {"Range": f"bytes={done}-"} if done else {}
    request = urllib.request.Request(url, headers=headers)  # noqa: S310
    with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
        # 206 means that the server continues where we stopped, and does not start again.
        missing = int(response.headers["Content-Length"])
        with partial.open("ab" if response.status == 206 else "wb") as file:
            while block := response.read(_BLOCK):
                file.write(block)
                missing -= len(block)
    if missing:
        raise ConnectionError(f"{missing} bytes are missing")


def _sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    download(Path(sys.argv[1]))
    print(f"The embedding model is in {sys.argv[1]}")
