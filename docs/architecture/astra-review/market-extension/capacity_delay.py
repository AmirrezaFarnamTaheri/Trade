"""Run the preceding-hour buy deferral sensitivity."""
from pathlib import Path
import subprocess
import sys

if __name__ == "__main__":
    subprocess.run([sys.executable,str(Path(__file__).with_name("capacity_replay.py")),"--delay-buys"], check=True)
