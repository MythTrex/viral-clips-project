"""
Autonomous AI Live Stream Clipping System - Entry Point.
Workflow: Paste YouTube Live or Twitch Live URL -> Automatic Processing -> Finished Shorts.
"""

import os
import sys

# Ensure .venv is used if available
base_dir = os.path.dirname(os.path.abspath(__file__))
venv_python = os.path.join(base_dir, ".venv", "Scripts", "python.exe")

if sys.executable.lower() != venv_python.lower() and os.path.exists(venv_python):
    import subprocess
    cmd = [venv_python, os.path.join(base_dir, "app", "pipeline.py")] + sys.argv[1:]
    sys.exit(subprocess.call(cmd))
else:
    sys.path.insert(0, base_dir)
    from app.pipeline import main
    main()
