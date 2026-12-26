"""The process that `sandbox.parse_isolated` starts.

Reads a file from standard input and writes the result to standard output as JSON.
Arguments: EXTENSION CPU_SECONDS MEMORY_BYTES.
"""

import json
import resource
import sys
from dataclasses import asdict
from typing import Any


def main(extension: str, cpu_seconds: int, memory_bytes: int) -> dict[str, Any]:
    # Set before any of the file is read. They cannot be lifted again.
    resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds + 1))
    resource.setrlimit(resource.RLIMIT_AS, (memory_bytes, memory_bytes))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))  # no writing to files
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

    from . import ParseError, parser_for

    try:
        parser = parser_for(f"file{extension}")
        return asdict(parser.parse(sys.stdin.buffer.read()))
    except ParseError as problem:
        return {"error": str(problem)}
    except (MemoryError, RecursionError):
        return {"error": "This file is too large or complex to read."}
    except Exception as problem:
        # Parsing libraries raise many kinds of errors on damaged files. The message
        # may quote the document, so only the type is passed on for the log.
        return {
            "error": "This file is damaged and cannot be read.",
            "cause": type(problem).__name__,
        }


if __name__ == "__main__":
    extension, cpu_seconds, memory_bytes = sys.argv[1:]
    json.dump(main(extension, int(cpu_seconds), int(memory_bytes)), sys.stdout)
