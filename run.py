"""Starts the reviewer app from any folder: python run.py [--port 8200]"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from witnessmark.__main__ import main  # noqa: E402

sys.argv[1:1] = ["serve"]
main()
