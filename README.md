# AutoIntel AI

**An automotive research desk for Pakistan and international markets.** Enter a question, select a category and region, and get a structured brief with links to retrieved sources. Covers cars, motorcycles, EVs, hybrids, commercial vehicles, manufacturers, market trends and emerging technology.

Built by **Shehryar Ali** as an AI course assignment and a portfolio application.

## Features

- A navy and charcoal Streamlit dashboard with market filters, suggested topics, progress, errors, history and Markdown download.
- A console interface that prints the full report and saves it as `research_brief.md`.
- One **Senior Automotive Industry Research Analyst**, one CrewAI task and Gemini Flash-Lite by default.
- Live Serper search with source IDs. Every published claim cites at least one source from the same run. The app drops unsupported citation IDs and numbers it cannot match to the cited evidence.
- Private, temporary Streamlit session storage and uniquely named report directories. The CLI keeps reports under `output/run-*/research_brief.md` by default.

## Architecture

```mermaid
flowchart LR
    UI[Streamlit dashboard] --> C[Shared CrewAI backend]
    CLI[Console app] --> C
    C --> T[One automotive research task]
    T --> A[One automotive research agent]
    A --> G[Google Gemini API]
    A --> S[SerperDevTool]
    T --> V[Validate source IDs and numeric evidence]
    V --> M[research_brief.md]
    M --> UI
    M --> CLI
```

The inputs enter through `crew.kickoff(inputs={"topic": topic})`; category and market also shape the task. The SerperDevTool subclass uses Serper’s organic results and tags each returned title and snippet. It does not add another agent or task. Gemini returns structured report data; Python checks it before rendering the final Markdown. Every saved brief includes the executive overview, findings, facts/statistics, trends, challenges, opportunities, conclusion and linked sources. Sections without evidence say so rather than substituting a guess.

## Run locally

**Use Python 3.12.** Create an isolated environment:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1` and copy with `Copy-Item .env.example .env`.

1. Get a [Gemini API key from Google AI Studio](https://aistudio.google.com/app/apikey) and a [Serper API key](https://serper.dev/).
2. Put the values into your local `.env`. Do not commit it. Set `GEMINI_MODEL=gemini-3.5-flash-lite` or leave it unset for the default. A Gemini text model available to your project is required. See the [Google model card](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite).
3. Start the dashboard:

   ```bash
   python -m streamlit run app.py
   ```

4. Or run the console assignment:

   ```bash
   python main.py "How is public EV charging developing in Pakistan?" \
     --category "Electric vehicles" --market "Pakistan"
   ```

Run `python main.py --help` for other markets and categories. A successful run prints the brief in the terminal; progress and the saved path go to stderr. No credentials are required to view the dashboard or run the offline tests.

## Deploy on Streamlit Community Cloud

1. Create a GitHub repository and upload the **contents of the extracted AutoIntel-AI folder**, including hidden configuration examples and `assets/styles.css`. Keep `.env`, actual `.streamlit/secrets.toml`, saved research and virtual environments out of Git.
2. In [Streamlit Community Cloud](https://share.streamlit.io/), choose **Create app**, select the GitHub repository and branch, and use **app.py** as the entry point.
3. In **Advanced settings**, select **Python 3.12** and paste your private TOML values into **Secrets**:

   ```toml
   GEMINI_API_KEY = "paste_your_gemini_key_here"
   SERPER_API_KEY = "paste_your_serper_key_here"
   GEMINI_MODEL = "gemini-3.5-flash-lite"
   ```

4. Deploy, open the app, load **Pakistan EV outlook**, and click **Generate research**. Verify that the report opens sources and downloads as `research_brief.md`. For startup errors, check the deployment log and confirm that Python, secrets, and the branch match these instructions.

See [Streamlit’s deployment guide](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy) for the current UI. Start with a private deployment while testing. If you make the app public, set provider quotas/spending controls; app cooldowns and concurrency limits are not user authentication and do not protect project quotas against all abuse.

## Project layout

```text
app.py                       Streamlit dashboard
main.py                      Console entry point
agents.py                    One analyst, bounded SerperDevTool
tasks.py                     One structured-output task
crew.py                      Shared kickoff and provider error handling
config.py                    Secret loading and model configuration
utils.py                     Request/evidence models, citations, Markdown, file output
assets/styles.css            Dashboard styles
.streamlit/config.toml       Theme and Streamlit settings
.streamlit/secrets.toml.example
.env.example                 Local secret names
output/.gitkeep              Local output folder
tests/test_app.py            Offline tests using mock provider responses
requirements.txt             Python dependencies
LICENSE
```

## Tests and limitations

```bash
python -m compileall -q .
python -m unittest discover -s tests -v
```

The suite checks dependency imports, the one-agent/one-task setup, native Gemini tool calls with mocked transport, Serper responses and rate-limit handling, citation filtering, concurrent file output, complete CLI text, and Streamlit UI/download/history. It never uses real credentials. For end-to-end acceptance, run a real Gemini + Serper query from your own account and inspect the source pages.

Search snippets are brief and can be stale or incomplete. The app does not open or archive source pages, verify every factual inference, guarantee that distinct domains are independent, or interpret numbers unavailable in snippets. When evidence is too thin, it reports the limitation and doesn’t invent a result. Browser history is session-only and may disappear on refresh, disconnect or restart; download anything you need to keep.

Keep personal data, confidential briefs and credentials out of research topics. Gemini processes questions; Serper receives the generated public search queries. CrewAI tracing and telemetry are disabled in this app. Provider availability, model access and API charges depend on your accounts.
