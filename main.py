"""
Main entry point for ForgeAI.
"""

import sys
import argparse
from pathlib import Path

from src.forgeai_orchestrator import ForgeAIOrchestrator


def main():
    parser = argparse.ArgumentParser(
        description="ForgeAI - The Agent That Builds Agents"
    )
    parser.add_argument(
        "--brief",
        type=str,
        help="Brief text (or use --brief-file)"
    )
    parser.add_argument(
        "--brief-file",
        type=str,
        help="Path to file containing brief text"
    )
    parser.add_argument(
        "--documents",
        type=str,
        required=True,
        help="Path to document folder"
    )
    parser.add_argument(
        "--interactive",
        action="store_true",
        help="Run interviewer interactively"
    )
    parser.add_argument(
        "--output",
        type=str,
        help="Output directory for artifacts"
    )

    args = parser.parse_args()

    # Get brief text
    if args.brief:
        brief_text = args.brief
    elif args.brief_file:
        with open(args.brief_file, 'r', encoding='utf-8') as f:
            brief_text = f.read()
    else:
        print("Error: Must provide --brief or --brief-file")
        parser.print_help()
        sys.exit(1)

    # Validate documents folder
    if not Path(args.documents).exists():
        print(f"Error: Document folder not found: {args.documents}")
        sys.exit(1)

    # Run ForgeAI
    orchestrator = ForgeAIOrchestrator()

    try:
        report = orchestrator.run(
            brief_text=brief_text,
            document_folder=args.documents,
            interactive=args.interactive,
            output_dir=args.output
        )
        print("\n✓ ForgeAI completed successfully")
        return 0
    except Exception as e:
        print(f"\n✗ ForgeAI failed: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
