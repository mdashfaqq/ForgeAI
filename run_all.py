"""
Run both backend and frontend for ForgeAI web application.
"""

import subprocess
import sys
import os
from pathlib import Path


def run_backend():
    """Run FastAPI backend."""
    print("Starting FastAPI backend on http://localhost:8000...")
    subprocess.run([sys.executable, "-m", "uvicorn", "backend.main:app", "--reload", "--host", "0.0.0.0", "--port", "8000"])


def run_frontend():
    """Run React frontend."""
    frontend_dir = Path("frontend")
    os.chdir(frontend_dir)

    # Check if node_modules exists
    if not Path("node_modules").exists():
        print("Installing frontend dependencies...")
        subprocess.run(["npm", "install"])

    print("Starting React frontend on http://localhost:3000...")
    subprocess.run(["npm", "run", "dev"])


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Run ForgeAI web application")
    parser.add_argument("--backend", action="store_true", help="Run only backend")
    parser.add_argument("--frontend", action="store_true", help="Run only frontend")

    args = parser.parse_args()

    if args.backend:
        run_backend()
    elif args.frontend:
        run_frontend()
    else:
        print("Run in separate terminals:")
        print("  Terminal 1: python run_all.py --backend")
        print("  Terminal 2: python run_all.py --frontend")
        print("\nOr use your preferred method to run both services.")
