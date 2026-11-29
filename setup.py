"""
Setup script for ForgeAI.
"""

import subprocess
import sys
from pathlib import Path


def check_python_version():
    """Check Python version."""
    if sys.version_info < (3, 8):
        print("Error: Python 3.8 or higher is required")
        sys.exit(1)
    print(f"[OK] Python {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}")


def install_dependencies():
    """Install Python dependencies."""
    print("Installing dependencies...")
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"])
        print("[OK] Dependencies installed")
    except subprocess.CalledProcessError:
        print("Error: Failed to install dependencies")
        sys.exit(1)


def check_ollama():
    """Check if Ollama is installed and running."""
    try:
        import requests
        response = requests.get("http://localhost:11434/api/tags", timeout=5)
        if response.status_code == 200:
            print("[OK] Ollama is running")
            models = response.json().get("models", [])
            if models:
                print(f"  Available models: {[m['name'] for m in models]}")
            else:
                print("  Warning: No models installed. Run: ollama pull llama3.2:3b")
            return True
    except:
        pass

    print("[!] Ollama not running. Install from https://ollama.ai")
    print("  Alternative: Set OPENAI_API_KEY in .env file")
    return False


def setup_directories():
    """Create necessary directories."""
    dirs = ["artifacts", "data/demo1/docs", "data/demo2/docs"]
    for dir_path in dirs:
        Path(dir_path).mkdir(parents=True, exist_ok=True)
    print("[OK] Directories created")


def setup_env():
    """Setup environment file."""
    env_file = Path(".env")
    env_example = Path(".env.example")

    if not env_file.exists() and env_example.exists():
        import shutil
        shutil.copy(env_example, env_file)
        print("[OK] Created .env from .env.example")
        print("  Edit .env to configure your settings")
    elif env_file.exists():
        print("[OK] .env already exists")
    else:
        print("[!] No .env.example found")


def main():
    """Run setup."""
    print("=" * 80)
    print("FORGEAI SETUP")
    print("=" * 80)
    print()

    check_python_version()
    print()

    setup_directories()
    print()

    setup_env()
    print()

    install_dependencies()
    print()

    check_ollama()
    print()

    print("=" * 80)
    print("SETUP COMPLETE")
    print("=" * 80)
    print()
    print("Next steps:")
    print("1. Edit .env to configure your LLM backend")
    print("2. If using Ollama: ollama pull llama3.2:3b")
    print("3. Run demo: python main.py --brief-file data/demo1/brief.txt --documents data/demo1/docs")
    print()


if __name__ == "__main__":
    main()
