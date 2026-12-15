"""Reproduce QCSF-6 with the original host in a temporary local clone."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
PIN = "960f806af62e8410dd8e60a48c29f384caa1001d"
Q6 = Path("research/visureach-system-evolution/aks-l-qcsf6")


def main():
    # Both the manifest and the live MCP check HEAD and the exact 0.6 plugin tree.
    subprocess.run(["git", "diff", "--exit-code", PIN, "--", Q6], cwd=ROOT, check=True)
    with TemporaryDirectory() as folder:
        subprocess.run(["git", "clone", "--quiet", "--no-checkout", "--local", ROOT, folder], check=True)
        subprocess.run(["git", "checkout", "--quiet", "--detach", PIN], cwd=folder, check=True)
        for args in [
            ["verify_checkpoint.py"],
            ["bench/recount.py", "bench/baseline.json", "--check", "bench/summary.json"],
            ["-m", "unittest", "-v", "test_checkpoint"],
        ]:
            subprocess.run([sys.executable, "-B", *args], cwd=Path(folder) / Q6, check=True)


if __name__ == "__main__":
    main()
