"""Runs a parser in its own process, so that a hostile file cannot harm the worker.

ADR 0007 explains what this does and does not protect against.
"""

import json
import logging
import signal
import subprocess
import sys
from pathlib import Path, PurePath

from .document import Heading, ParsedDocument, ParseError

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 120
MEMORY_BYTES = 1024 * 1024 * 1024

_BACKEND = Path(__file__).resolve().parent.parent.parent
_TOO_COMPLEX = "This file is too large or complex to read."


def parse_isolated(
    filename: str,
    data: bytes,
    *,
    timeout: int = TIMEOUT_SECONDS,
    memory: int = MEMORY_BYTES,
) -> ParsedDocument:
    """Parse a file, or raise ParseError if it is damaged or needs too much."""
    try:
        # Only the extension is passed on, because the name comes from the user.
        run = subprocess.run(  # noqa: S603
            [
                sys.executable,
                "-m",
                "rag.parsing",
                PurePath(filename).suffix,
                str(timeout),
                str(memory),
            ],
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,  # library warnings can quote the document
            timeout=timeout,
            cwd=_BACKEND,
            # Leaves out the worker's settings, which include the database password.
            env={"PYTHONDONTWRITEBYTECODE": "1"},
        )
    except subprocess.TimeoutExpired:
        raise ParseError(_TOO_COMPLEX) from None
    if run.returncode == -signal.SIGXCPU:
        raise ParseError(_TOO_COMPLEX)
    if run.returncode != 0:
        # Not the file's fault as far as we know, so let the caller try again.
        raise RuntimeError(f"The parser process ended with code {run.returncode}")

    result = json.loads(run.stdout)
    if "cause" in result:
        logger.warning("Could not parse a file: %s", result["cause"])
    if "error" in result:
        raise ParseError(result["error"])
    return ParsedDocument(
        text=result["text"],
        headings=tuple(Heading(**heading) for heading in result["headings"]),
        page_starts=tuple(result["page_starts"]),
        page_labels=tuple(result["page_labels"]),
    )
