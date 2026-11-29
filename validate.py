"""
Validation script to verify ForgeAI components are properly set up.
"""

import sys
from pathlib import Path


def validate_structure():
    """Validate project structure."""
    print("Validating project structure...")

    required_files = [
        "main.py",
        "setup.py",
        "requirements.txt",
        "src/__init__.py",
        "src/forgeai_orchestrator.py",
        "src/core/__init__.py",
        "src/core/models.py",
        "src/core/config.py",
        "src/core/base.py",
        "src/core/llm_client.py",
        "src/core/embedding_client.py",
        "src/core/document_parser.py",
        "src/components/__init__.py",
        "src/components/intake_interviewer.py",
        "src/components/groundability_guard.py",
        "src/components/agent_generator.py",
        "src/components/eval_generator.py",
        "src/components/critic_optimizer.py",
        "src/components/report_generator.py",
        "src/tools/__init__.py",
        "src/tools/base_tool.py",
        "src/tools/csv_lookup_tool.py",
        "src/tools/calculator_tool.py",
        "src/tools/http_api_tool.py",
        "src/tools/current_date_tool.py",
        "src/eval/__init__.py",
        "src/eval/judge.py",
        "src/chat/__init__.py",
        "src/chat/chat_runner.py",
    ]

    required_dirs = [
        "prompts",
        "data/demo1/docs",
        "data/demo2/docs",
        "docs",
    ]

    required_prompts = [
        "prompts/intake_interviewer.txt",
        "prompts/groundability_guard.txt",
        "prompts/agent_generator.txt",
        "prompts/eval_generator.txt",
        "prompts/judge.txt",
        "prompts/critic_optimizer.txt",
    ]

    required_docs = [
        "data/demo1/brief.txt",
        "data/demo1/docs/leave_policy.txt",
        "data/demo1/docs/benefits_policy.txt",
        "data/demo1/docs/work_hours_policy.txt",
        "data/demo2/brief.txt",
        "data/demo2/docs/parts_catalog.csv",
        "data/demo2/docs/suppliers.txt",
        "data/demo2/docs/pricing_policy.txt",
    ]

    all_valid = True

    for file_path in required_files:
        if not Path(file_path).exists():
            print(f"  [MISSING] {file_path}")
            all_valid = False
        else:
            print(f"  [OK] {file_path}")

    for dir_path in required_dirs:
        if not Path(dir_path).exists():
            print(f"  [MISSING DIR] {dir_path}")
            all_valid = False
        else:
            print(f"  [OK DIR] {dir_path}")

    for file_path in required_prompts:
        if not Path(file_path).exists():
            print(f"  [MISSING PROMPT] {file_path}")
            all_valid = False
        else:
            print(f"  [OK PROMPT] {file_path}")

    for file_path in required_docs:
        if not Path(file_path).exists():
            print(f"  [MISSING DOC] {file_path}")
            all_valid = False
        else:
            print(f"  [OK DOC] {file_path}")

    return all_valid


def validate_imports():
    """Validate Python imports."""
    print("\nValidating Python imports...")

    try:
        import pydantic
        print(f"  [OK] pydantic {pydantic.__version__}")
    except ImportError:
        print("  [MISSING] pydantic")
        return False

    try:
        import requests
        print(f"  [OK] requests")
    except ImportError:
        print("  [MISSING] requests")
        return False

    try:
        import pypdf
        print(f"  [OK] pypdf")
    except ImportError:
        print("  [MISSING] pypdf")
        return False

    try:
        import sentence_transformers
        print(f"  [OK] sentence-transformers")
    except ImportError:
        print("  [MISSING] sentence-transformers")
        return False

    try:
        import sklearn
        print(f"  [OK] scikit-learn")
    except ImportError:
        print("  [MISSING] scikit-learn")
        return False

    try:
        import openai
        print(f"  [OK] openai")
    except ImportError:
        print("  [MISSING] openai")
        return False

    return True


def validate_components():
    """Validate component imports."""
    print("\nValidating component imports...")

    try:
        import src.core.models
        print("  [OK] Core models")
    except ImportError as e:
        print(f"  [ERROR] Core models: {e}")
        return False

    try:
        from src.tools import registry
        print("  [OK] Tool registry")
    except ImportError as e:
        print(f"  [ERROR] Tool registry: {e}")
        return False

    try:
        import src.components
        print("  [OK] Components")
    except ImportError as e:
        print(f"  [ERROR] Components: {e}")
        return False

    try:
        from src.forgeai_orchestrator import ForgeAIOrchestrator
        print("  [OK] Orchestrator")
    except ImportError as e:
        print(f"  [ERROR] Orchestrator: {e}")
        return False

    return True


def main():
    """Run validation."""
    print("=" * 80)
    print("FORGEAI VALIDATION")
    print("=" * 80)
    print()

    structure_ok = validate_structure()
    imports_ok = validate_imports()
    components_ok = validate_components()

    print()
    print("=" * 80)
    if structure_ok and imports_ok and components_ok:
        print("VALIDATION PASSED")
        print("=" * 80)
        print("\nAll components are properly set up!")
        print("\nNext steps:")
        print("1. Configure LLM backend in .env (Ollama or OpenAI)")
        print("2. Run demo: python main.py --brief-file data/demo1/brief.txt --documents data/demo1/docs")
        return 0
    else:
        print("VALIDATION FAILED")
        print("=" * 80)
        print("\nSome components are missing. Please review the errors above.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
