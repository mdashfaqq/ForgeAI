# ForgeAI demo script

This script is for a roughly 6 to 8 minute walkthrough. The quoted lines are
spoken narration. Text in brackets is an action for the presenter, not something
to read aloud.

## Before recording

- Start Ollama and confirm the configured model is available.
- Start the backend from the `forgeai` folder:

  ```powershell
  python -m uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
  ```

- Start the frontend in a second terminal:

  ```powershell
  cd frontend
  npm run dev
  ```

- Open the frontend at `http://localhost:3000`.
- Check the model and provider settings in `.env`.
- Use Fast Mode for the demo build. It evaluates a smaller sample, uses one
  judge, and skips optimization rounds. Its score is preliminary.
- Have the HR policy documents in `data/demo1/docs` ready. If time allows, also
  show the procurement documents in `data/demo2/docs`.
- Do not read out a made-up score or claim a build succeeded if the UI shows an
  error. Use the result shown on screen.

## 0:00 | Introduction

[Show the Build Agent page.]

**Presenter:**  
"Hi, I'm [your name]. This is ForgeAI, a system that builds an AI agent from a
short brief and a folder of documents. It turns the request into requirements,
checks whether the documents support those requirements, creates an agent
definition, and evaluates the result."

## 0:30 | What goes into a build

[Point to the brief and document folder fields.]

**Presenter:**  
"The brief describes what the agent should do. The document folder provides the
source material it is allowed to use. I’ll start with an HR policy assistant.
The example button fills in the brief and the HR document path for me."

[Click **HR policy assistant**.]

**Presenter:**  
"I’m leaving Fast Mode on for this walkthrough. That gives me a quicker,
preliminary evaluation. For a fuller evaluation, I can turn it off and let the
system run its optimization rounds."

## 1:00 | Build the HR assistant

[Confirm the brief and `data/demo1/docs`. Click **Quick Build**.]

**Presenter:**  
"The build is running. The progress panel tells me which stage is active. First,
ForgeAI gathers requirements from the brief. Then it reads the documents and
checks that the requested topics are covered."

[While the build runs, point to the progress stage as it changes.]

**Presenter:**  
"For this example, the documents cover leave, benefits, and work hours. If a
requested topic were missing from the source material, the coverage check
should flag that instead of treating it as supported."

"Once coverage passes, ForgeAI creates the agent definition and prepares test
cases from the requirements and documents. Fast Mode evaluates a smaller sample
so I can get an initial result sooner."

[Wait for the build to finish. If it is still running, continue speaking briefly
about the stages. Do not stop or reload the backend during the build.]

## 2:30 | Read the result

[When the UI shows a completed build, point to the result card.]

**Presenter:**  
"The build has completed. The result shows the score, how many sampled tests
passed, and the confidence level. The score shown here is from Fast Mode, so it
is a quick indication rather than the full evaluation."

[Read the actual agent name, score, passed count, and confidence shown on
screen. Expand recommendations or remaining failures if present.]

**Presenter:**  
"I can also see the recommendations and any remaining failures. That makes it
easier to decide whether to inspect the agent definition, improve the source
documents, or run a fuller evaluation."

## 3:10 | Inspect the generated files

[Open the Artifacts page. Expand the newest run and select `requirements.json`,
`groundability.json`, or `agent_definition.json`, depending on which files are
available.]

**Presenter:**  
"Each build saves its outputs as artifacts. The requirements file records what
the system inferred from the brief. The groundability report records the
document coverage check. The agent definition contains the generated system
prompt, retrieval settings, tools, and output contract."

[Select `evaluation_set.json` or a scorecard if it exists.]

**Presenter:**  
"The evaluation files let me review which tests were used and how the build
scored. I can inspect these results instead of relying only on the summary in
the interface."

## 4:00 | Chat with the generated agent

[Open the Chat page. Enter the path to the generated `agent_definition.json`
and set the document folder to `data/demo1/docs`. Use the actual run directory
shown in Artifacts.]

**Presenter:**  
"Now I’ll try the generated agent. I’ll ask a question that the leave policy
answers directly."

[Send: **How many days of paid annual leave do shore-based employees receive?**]

**Presenter:**  
"The policy says shore-based employees receive 20 days of paid annual leave per
year, accruing monthly. I’m checking that the agent’s answer reflects the
document and shows its source."

[Read the actual response and source display. Do not present the sample answer
as the agent's output if it differs.]

[Send: **What is the overtime rate for hours over 50 in a week?**]

**Presenter:**  
"This question checks a specific rule in the work hours policy. The document
sets the overtime rate at twice the regular hourly rate for hours over 50."

[Read the actual response. If the answer is incorrect or has no source, say so
and show the relevant document in Artifacts rather than implying it worked.]

## 5:00 | Optional procurement example

[Return to Build Agent and click **Parts procurement assistant**. Keep Fast Mode
on. Start the build only if time permits.]

**Presenter:**  
"The same workflow can be used for a different task. This brief asks for help
finding ship spare parts, checking availability, comparing supplier prices,
and calculating costs. The documents are different, but the build stages are
the same."

[If the build completes during the recording, read its real result and inspect
the generated tools. If it does not, explain that this is a second example and
show the source files or a previously completed run. Do not claim a new build
completed unless it did.]

## 6:00 | Wrap-up

[Return to the completed HR result or the Artifacts page.]

**Presenter:**  
"That was ForgeAI: a brief and source documents go in, and an agent definition,
evaluation results, and build artifacts come out. The coverage check helps
catch requests the documents cannot support, and the evaluation gives me
evidence to review before I use the generated agent."

"Thanks for watching."

## If something goes wrong during recording

- If the build is slow, keep the backend running. Explain the current stage
  while you wait, or record the build separately and edit the waiting time.
- If the backend is stopped during a build, that build will be interrupted.
  Restart the backend and submit a new build.
- If the coverage check rejects the brief, inspect `groundability.json` and
  confirm the document folder contains the expected files.
- If Ollama times out or returns an error, show the error honestly. Check that
  Ollama is running and that the model configured in `.env` is installed.
- If chat returns an unexpected answer, compare it with the source document and
  describe what happened. Do not replace the live result with a scripted claim.
