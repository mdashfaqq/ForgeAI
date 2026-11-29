"""
Streamlit web UI for ForgeAI.
Provides a user-friendly interface for building and testing agents.
"""

import streamlit as st
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

from src.forgeai_orchestrator import ForgeAIOrchestrator
from src.chat.chat_runner import ChatRunner


def main():
    """Main Streamlit app."""
    st.set_page_config(
        page_title="ForgeAI - The Agent That Builds Agents",
        page_icon="🤖",
        layout="wide"
    )

    st.title("🤖 ForgeAI")
    st.markdown("The Agent That Builds Agents")
    st.markdown("---")

    # Sidebar
    st.sidebar.title("Navigation")
    page = st.sidebar.radio(
        "Select Page",
        ["Build Agent", "Chat with Agent", "View Artifacts"]
    )

    if page == "Build Agent":
        build_agent_page()
    elif page == "Chat with Agent":
        chat_agent_page()
    elif page == "View Artifacts":
        view_artifacts_page()


def build_agent_page():
    """Page for building new agents."""
    st.header("🔨 Build New Agent")

    col1, col2 = st.columns([1, 1])

    with col1:
        st.subheader("Input")
        brief = st.text_area(
            "Brief",
            placeholder="I need an assistant that...",
            height=150,
            help="Describe what kind of agent you need in one paragraph"
        )

        document_folder = st.text_input(
            "Document Folder",
            placeholder="data/demo1/docs",
            help="Path to folder containing documents (PDF, CSV, TXT)"
        )

        interactive = st.checkbox(
            "Interactive Mode",
            value=True,
            help="Ask clarifying questions during requirements gathering"
        )

        build_button = st.button("Build Agent", type="primary")

    with col2:
        st.subheader("Configuration")
        st.info("Configuration loaded from .env file")

        st.markdown("### Current Settings")
        st.code("""
Max Iterations: 3
Judge Count: 3
Min Test Cases: 20
        """, language="text")

    if build_button:
        if not brief:
            st.error("Please provide a brief")
            return

        if not document_folder:
            st.error("Please provide a document folder path")
            return

        if not Path(document_folder).exists():
            st.error(f"Document folder not found: {document_folder}")
            return

        # Show progress
        progress_bar = st.progress(0)
        status_text = st.empty()

        try:
            orchestrator = ForgeAIOrchestrator()

            status_text.text("Initializing...")
            progress_bar.progress(10)

            status_text.text("Running ForgeAI pipeline...")
            progress_bar.progress(20)

            with st.spinner("Building agent... This may take several minutes"):
                report = orchestrator.run(
                    brief_text=brief,
                    document_folder=document_folder,
                    interactive=interactive
                )

            progress_bar.progress(100)
            status_text.text("Complete!")

            st.success("✅ Agent built successfully!")

            # Show results
            st.subheader("Results")
            col1, col2, col3 = st.columns(3)

            with col1:
                st.metric("Overall Score", f"{report.scorecard.overall_score:.1%}")

            with col2:
                st.metric("Passed", f"{report.scorecard.passed}/{report.scorecard.total_cases}")

            with col3:
                st.metric("Confidence", report.confidence_level.upper())

            # Show quality report
            with st.expander("View Quality Report"):
                st.text(report.generated_at.strftime("%Y-%m-%d %H:%M:%S UTC"))
                st.text(f"Agent: {report.agent_definition.name}")
                st.text(f"Description: {report.agent_definition.description}")
                st.text(f"Overall Score: {report.scorecard.overall_score:.2%}")
                st.text(f"Passed: {report.scorecard.passed}/{report.scorecard.total_cases}")
                st.text(f"Grounding Rate: {report.scorecard.grounding_rate:.2%}")
                st.text(f"Refusal Accuracy: {report.scorecard.refusal_accuracy:.2%}")

                if report.remaining_failures:
                    st.text(f"Remaining Failures: {', '.join(report.remaining_failures)}")

                st.text("\nRecommendations:")
                for i, rec in enumerate(report.recommendations, 1):
                    st.text(f"{i}. {rec}")

            # Save agent path for chat page
            st.session_state.last_agent_path = None  # Would be set from orchestrator
            st.session_state.last_doc_folder = document_folder

        except Exception as e:
            st.error(f"Error building agent: {e}")
            import traceback
            st.text(traceback.format_exc())


def chat_agent_page():
    """Page for chatting with agents."""
    st.header("💬 Chat with Agent")

    # Agent selection
    agent_path = st.text_input(
        "Agent Definition Path",
        placeholder="artifacts/run_20231126_120000/agent_definition.json",
        help="Path to agent definition JSON file"
    )

    document_folder = st.text_input(
        "Document Folder",
        placeholder="data/demo1/docs",
        help="Path to document folder"
    )

    if not agent_path or not document_folder:
        st.info("Please provide agent definition path and document folder")
        return

    if not Path(agent_path).exists():
        st.error(f"Agent definition not found: {agent_path}")
        return

    if not Path(document_folder).exists():
        st.error(f"Document folder not found: {document_folder}")
        return

    # Load agent info
    try:
        import json
        with open(agent_path, 'r') as f:
            agent_data = json.load(f)

        st.subheader(f"Agent: {agent_data.get('name', 'Unknown')}")
        st.text(agent_data.get('description', 'No description'))
    except Exception as e:
        st.error(f"Error loading agent: {e}")
        return

    # Chat interface
    if "messages" not in st.session_state:
        st.session_state.messages = []

    # Display chat history
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    # Chat input
    if prompt := st.chat_input("Ask a question..."):
        # Add user message
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        # Generate response
        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                try:
                    # Load and run agent
                    from src.core.models import AgentDefinition
                    agent = AgentDefinition(**agent_data)
                    runner = ChatRunner(agent, document_folder)
                    response = runner.chat(prompt)

                    st.markdown(response)

                    # Add assistant message
                    st.session_state.messages.append({"role": "assistant", "content": response})

                except Exception as e:
                    st.error(f"Error: {e}")
                    import traceback
                    st.text(traceback.format_exc())

    # Clear chat button
    if st.button("Clear Chat"):
        st.session_state.messages = []
        st.rerun()


def view_artifacts_page():
    """Page for viewing generated artifacts."""
    st.header("📁 View Artifacts")

    artifacts_dir = Path("artifacts")

    if not artifacts_dir.exists():
        st.info("No artifacts found. Run the agent builder first.")
        return

    # List run directories
    run_dirs = sorted([d for d in artifacts_dir.iterdir() if d.is_dir()], reverse=True)

    if not run_dirs:
        st.info("No artifact runs found.")
        return

    selected_run = st.selectbox(
        "Select Run",
        run_dirs,
        format_func=lambda x: x.name
    )

    if selected_run:
        st.subheader(f"Artifacts: {selected_run.name}")

        # List files
        files = list(selected_run.glob("*"))
        files = [f for f in files if f.is_file()]

        if not files:
            st.info("No files in this run.")
            return

        for file in files:
            with st.expander(f"📄 {file.name}"):
                try:
                    if file.suffix == '.json':
                        import json
                        with open(file, 'r') as f:
                            content = json.load(f)
                        st.json(content)
                    elif file.suffix == '.txt':
                        with open(file, 'r', encoding='utf-8') as f:
                            content = f.read()
                        st.text(content)
                    else:
                        st.text(f"Binary file: {file.stat().st_size} bytes")
                except Exception as e:
                    st.error(f"Error reading file: {e}")


if __name__ == "__main__":
    main()
