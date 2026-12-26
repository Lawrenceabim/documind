"""Downloads the embedding model: python -m rag.model_download DIRECTORY

Uses only the standard library, so the Docker build can run it before the
application's dependencies are installed.
"""

import hashlib
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

# The ONNX export that Chroma publishes and uses as its own default.
URL = "https://chroma-onnx-models.s3.amazonaws.com/all-MiniLM-L6-v2/onnx.tar.gz"
SHA256 = "913d7300ceae3b2dbc2c50d1de4baacab4be7b9380491c27fab7418616a16ec3"
FILES = ("tokenizer.json", "model.onnx")


def download(directory: Path) -> None:
    if all((directory / name).is_file() for name in FILES):
        return
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryFile() as archive:
        digest = hashlib.sha256()
        with urllib.request.urlopen(URL, timeout=60) as response:
            while block := response.read(1024 * 1024):
                digest.update(block)
                archive.write(block)
        if digest.hexdigest() != SHA256:
            raise SystemExit("The downloaded model does not match its checksum. Try again.")
        archive.seek(0)
        with tarfile.open(fileobj=archive, mode="r:gz") as tar:
            for name in FILES:
                member = tar.extractfile(f"onnx/{name}")
                if member is None:
                    raise SystemExit(f"The model archive has no {name}.")
                # Written under another name first, so an interrupted run is not
                # mistaken for a finished one.
                partial = directory / f"{name}.partial"
                with member, partial.open("wb") as target:
                    while block := member.read(1024 * 1024):
                        target.write(block)
                partial.replace(directory / name)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    download(Path(sys.argv[1]))
    print(f"The embedding model is in {sys.argv[1]}")
