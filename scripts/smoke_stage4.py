"""Stage 4 full owned infrastructure + actual local Ollama/Elasticsearch integration."""

import subprocess
import sys
from pathlib import Path

if __name__ == "__main__":
    raise SystemExit(subprocess.call([
        sys.executable, str(Path(__file__).with_name("smoke_stage3.py")), "--retrieval", *sys.argv[1:],
    ]))
