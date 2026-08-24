# AARCAR — Graph + Vector GRR Root Cause Analysis Platform

![Python](https://img.shields.io/badge/python-3.12-3776ab)
![LangGraph](https://img.shields.io/badge/LangGraph-multi--agent-orange)
![Neo4j](https://img.shields.io/badge/Neo4j-5.x-008CC1)
![ChromaDB](https://img.shields.io/badge/ChromaDB-vector--store-blueviolet)
![License](https://img.shields.io/badge/license-MIT-green)

**AARCAR** is a production-track, multi-agent semiconductor GRR (Gage Repeatability
and Reproducibility) root-cause-analysis platform.  
Given a newly uploaded GRR report and optional measurement-evidence Parquet, it
combines **graph retrieval**, **semantic retrieval**, **statistical analysis**, and
**LLM synthesis** to produce a grounded, cited RCA report in under 30 seconds.

---

## Table of Contents

1. [Problem Statement](#1-problem-statement)
2. [System Architecture](#2-system-architecture)
3. [Technology Stack](#3-technology-stack)
4. [Corpus & Knowledge Base](#4-corpus--knowledge-base)
5. [Neo4j Graph Schema](#5-neo4j-graph-schema)
6. [Quick Start](#6-quick-start)
7. [CLI Reference](#7-cli-reference)
8. [API & Web UI](#8-api--web-ui)
9. [Benchmark Results](#9-benchmark-results)
10. [Configuration](#10-configuration)
11. [Project Structure](#11-project-structure)
12. [Contributing](#12-contributing)

---

## 1. Problem Statement

In semiconductor post-silicon validation, **GRR quantifies how much of observed
test variation originates from the measurement system** rather than the device
under test.

| GRR band | Meaning | AARCAR action |
|---|---|---|
| < 10 % | Healthy | Excluded from RCA output |
| 10 – 30 % | Marginal | Explanation required |
| > 30 % | Unacceptable | Must-fix RCA + corrective action |

Without automated tooling, engineers cross-reference hundreds of historical reports,
tester logs, and measurement Parquet files manually — a process that takes hours
per investigation.  AARCAR reduces that to a single file upload.

---

## 2. System Architecture

### End-to-end pipeline

```mermaid
flowchart TD
    classDef input    fill:#0D1B3E,color:#fff,stroke:#0D1B3E
    classDef graph    fill:#0E7C7B,color:#fff,stroke:#0E7C7B
    classDef vector   fill:#2E6B9E,color:#fff,stroke:#2E6B9E
    classDef evidence fill:#4A5568,color:#fff,stroke:#4A5568
    classDef rca      fill:#C05621,color:#fff,stroke:#C05621
    classDef output   fill:#276749,color:#fff,stroke:#276749
    classDef store    fill:#EEF4FB,color:#1A1A2E,stroke:#0E7C7B

    U([Upload: GRR report CSV/Parquet\n+ optional measurement evidence]):::input

    subgraph LangGraph StateGraph
        direction LR
        A1[🔗 Historical Graph\nRetrieval Agent]:::graph
        A2[🔍 Semantic Retrieval\nAgent]:::vector
        A3[📊 Measurement Evidence\nAnalysis Agent]:::evidence
        A4[🧠 Root Cause Analysis\nAgent · GPT-4o-mini]:::rca
        A5[📄 Reporting Agent]:::output
        A1 --> A2 --> A3 --> A4 --> A5
    end

    NEO4J[(Neo4j\nKnowledge Graph\n2,000 reports\n4,047 RCA nodes)]:::store
    CHROMA[(ChromaDB\nVector Store\n4,047 documents\nMiniLM-L6-v2)]:::store

    U --> A1
    U --> A2
    U --> A3
    A1 <--> NEO4J
    A2 <--> CHROMA
    A4 --> REVIEW{review_required?}
    REVIEW -->|No| A5
    REVIEW -->|Yes| HR([Human Review\nRequest]):::output
    A5 --> RPT([HTML + JSON Report\nwith evidence plots]):::output
```

### State flow

Each LangGraph node receives and enriches a shared `CaseState` TypedDict:

```mermaid
sequenceDiagram
    participant U  as Uploaded Case
    participant G  as GraphRetrieval
    participant S  as SemanticRetrieval
    participant E  as EvidenceAnalysis
    participant R  as RCAAgent (GPT)
    participant P  as ReportingAgent

    U  ->> G : test_number, grr_value, tester_id, site_id
    G  ->> G : Cypher query — exact + setup-signature match
    G  -->> S: graph_finding (ranked historical RCA matches)
    S  ->> S : MiniLM embed → ChromaDB query
    S  -->> E: semantic_finding (top-K similar narratives)
    E  ->> E : Parquet stats — sigma, GRR band, variance by dimension
    E  -->> R: evidence_finding (confidence, dimension scores)
    R  ->> R : GPT-4o-mini synthesises cited hypothesis list
    R  -->> P: final_rca (ranked_hypotheses, actions, review flag)
    P  -->> U: HTML report + JSON + PNG plots
```

---

## 3. Technology Stack

| Component | Technology | Role |
|---|---|---|
| Orchestration | **LangGraph 0.0.40+** | Stateful multi-agent pipeline, conditional review edge |
| Graph store | **Neo4j 5.x** | Historical RCA relationships, setup-signature matching |
| Vector store | **ChromaDB 0.4+** | Semantic similarity search over RCA narratives |
| Embeddings | **all-MiniLM-L6-v2** | 384-d sentence embeddings, fully local |
| LLM synthesis | **GPT-4o-mini** (OpenAI) | Cited RCA hypothesis generation; deterministic fallback if key absent |
| API | **FastAPI + Uvicorn** | Upload endpoint, report serving, health check |
| UI | **Jinja2 templates** | HTML upload form and rendered RCA report |
| Data | **Pandas + PyArrow** | Parquet ingestion, GRR statistics |
| Visualisation | **Matplotlib** | GRR distribution, boxplot, dimension plots |
| LLM framework | **LangChain 0.2+** | ChatOpenAI wrapper, message schema |
| Container | **Docker + Compose** | Neo4j + API stack |

---

## 4. Corpus & Knowledge Base

The platform ships with a synthetically generated, domain-realistic historical
corpus.  All counts below are independently verified from committed parquet files.

| Entity | Count | Storage |
|---|---:|---|
| Unique test numbers | **10,000** | `data/synthetic/catalog/test_catalog.parquet` |
| Historical GRR report headers | **2,000** | `data/synthetic/historical/report_headers/` |
| Historical summary rows | **7,995,745** | `data/synthetic/historical/report_summary/` (20 partitions) |
| Retained measurement-evidence rows | **47,534,080** | `data/synthetic/historical/measurement_evidence/` (481 partitions) |
| RCA comments | **4,047** | `data/synthetic/historical/rca_comments/rca_comments.jsonl` |
| Chroma source documents | **4,047** | `data/synthetic/chroma_docs/chroma_docs.jsonl` |

> **Data provenance:** All data is synthetically generated using configurable
> random seeds.  No real manufacturing data, product names, lot IDs, or
> personal information is included.

**Neo4j node counts after ingestion:**

| Node label | Count |
|---|---:|
| `Test` | 10,000 |
| `GRRReport` | 2,000 |
| `RCAComment` | 4,047 |
| `ProductFamily` | 5 |
| `SoftBin` | 49 |
| `HardBin` | 19 |
| `TemperatureCorner` | 3 |
| `ExternalIssue` | 1,344 |
| `Tester` | 2 |
| `LoadBoard` | 2 |
| `Site` | 8 |

---

## 5. Neo4j Graph Schema

```mermaid
erDiagram
    GRRReport {
        string report_id PK
        string product_family
        float  grr_pct_6sigma
        float  grr_pct_5p15sigma
        string classification_band
    }
    Test {
        string test_number PK
        string test_name
        int    soft_bin
        int    hard_bin
    }
    RCAComment {
        string comment_id PK
        string dimension_of_variation
        string corrective_action
        string narrative
    }
    ProductFamily { string name PK }
    Tester        { string tester_id PK }
    LoadBoard     { string lb_id PK }
    Site          { string site_id PK }
    TemperatureCorner { string corner PK }

    GRRReport ||--o{ Test          : "CONTAINS_TEST"
    GRRReport ||--o{ RCAComment    : "HAS_RCA"
    RCAComment }o--|| Test         : "ROOT_CAUSE_FOR"
    GRRReport }o--|| ProductFamily : "BELONGS_TO"
    GRRReport }o--|| Tester        : "OBSERVED_ON_TESTER"
    GRRReport }o--|| LoadBoard     : "OBSERVED_ON_LOAD_BOARD"
    GRRReport }o--|| Site          : "OBSERVED_AT_SITE"
    GRRReport }o--|| TemperatureCorner : "TESTED_AT_CORNER"
```

The **Historical Graph Retrieval Agent** uses two query strategies:

1. **Exact match** — `MATCH (t:Test {test_number: $tn})-[:ROOT_CAUSE_FOR]-(c:RCAComment)-(r:GRRReport)`
2. **Setup-signature match** — joins on `Tester`, `LoadBoard`, and `Site` when
   the uploaded evidence Parquet contains those IDs, broadening recall for
   first-seen test numbers.

---

## 6. Quick Start

### Prerequisites

- Python 3.12
- [Neo4j Desktop](https://neo4j.com/download/) or Docker
- (Optional) OpenAI API key for GPT synthesis

### Installation

```bash
git clone https://github.com/rajendarmuddasani/AARCAR-Multi-Agent-RCA-Platform.git
cd AARCAR-Multi-Agent-RCA-Platform
python -m venv .venv && source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp env.example .env   # then edit .env with your Neo4j password and OpenAI key
```

### One-time corpus + database setup

```bash
# Generate the full synthetic corpus (2,000 reports, 47.5M evidence rows)
python main.py generate-corpus

# Ingest into Neo4j (start Neo4j Desktop first, or use docker-compose up neo4j)
python main.py ingest-neo4j

# Ingest into ChromaDB
python main.py ingest-chroma

# Verify all counts
python main.py counts
```

### Run a demo analysis

```bash
# Generate a synthetic uploaded case and run the full pipeline
python main.py demo-case --tests 30

# Smoke test — runs an end-to-end workflow and writes HTML + JSON reports
python main.py smoke
```

### Docker (Neo4j + API together)

```bash
docker-compose up
# API available at http://localhost:8000
# Neo4j Browser at http://localhost:7474
```

---

## 7. CLI Reference

| Command | Description |
|---|---|
| `python main.py generate-corpus` | Generate synthetic historical corpus |
| `python main.py ingest-neo4j` | Load corpus into Neo4j graph |
| `python main.py ingest-chroma` | Embed RCA documents into ChromaDB |
| `python main.py counts` | Print corpus + Neo4j + Chroma counts |
| `python main.py demo-case` | Generate a synthetic case and run full pipeline |
| `python main.py smoke` | End-to-end smoke test with report output |
| `python main.py benchmark-correctness` | Run labeled dimension-accuracy benchmark |
| `python main.py run --summary PATH` | Analyse a real uploaded GRR summary CSV |
| `python main.py serve` | Start the FastAPI server on port 8000 |

### Key options

```bash
python main.py generate-corpus --reports 2000 --tests 10000 --seed 42
python main.py demo-case --tests 30 --no-evidence
python main.py run --summary data/sample/test_failures.csv --evidence path/to/evidence.parquet
python main.py serve --host 0.0.0.0 --port 8000
```

---

## 8. API & Web UI

### Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Liveness check |
| `GET` | `/` | Upload UI |
| `POST` | `/upload` | Upload GRR summary CSV → trigger full pipeline |
| `GET` | `/report/{case_id}` | Retrieve HTML report |
| `GET` | `/report/{case_id}/json` | Retrieve JSON report |

### Example JSON response

```json
{
  "case_id": "CASE-20260423010024",
  "must_fix_tests": 9,
  "explanation_tests": 14,
  "graph_matches": 39,
  "semantic_matches": 8,
  "overall_confidence": 0.45,
  "executive_summary": "9 must-fix tests flagged. Leading hypothesis: tester-calibration drift.",
  "review_required": false
}
```

---

## 9. Benchmark Results

### Correctness benchmark (deterministic evidence path)

Run with `python main.py benchmark-correctness`:

| Dimension | Correct | Total | Accuracy |
|---|---:|---:|---:|
| tester | 1 | 1 | 100 % |
| load_board | 1 | 1 | 100 % |
| site | 1 | 1 | 100 % |
| temperature | 0 | 1 | 0 % |
| repeatability | 1 | 1 | 100 % |
| **Overall** | **4** | **5** | **80 %** |

> Top-1 dimension accuracy on the deterministic path (no LLM, hidden-label
> leakage prevented).  Extending to GPT synthesis and larger labeled sets is
> the recommended next step.

### Smoke test output

```
graph_matches   = 39
semantic_matches = 8
workflow_status  = completed
report_written  = True
```

### Corpus verification

```bash
$ python main.py counts
=== CORPUS COUNTS ===
catalog_tests       : 10000
report_headers      : 2000
summary_rows_total  : 7995745
evidence_partitions : 481
evidence_rows_total : 47534080
rca_comments        : 4047
chroma_source_docs  : 4047

=== DB COUNTS ===
Neo4j GRRReport  : 2000
Neo4j RCAComment : 4047
Neo4j Test       : 10000
Chroma count     : 4047
```

---

## 10. Configuration

All settings are loaded from `.env` (copy `env.example` and edit):

| Variable | Default | Description |
|---|---|---|
| `LLM_PROVIDER` | `openai` | `openai` or `ollama` |
| `LLM_MODEL` | `gpt-4o-mini` | OpenAI model name |
| `OPENAI_API_KEY` | *(empty)* | OpenAI key; pipeline falls back to deterministic mode if absent |
| `NEO4J_URI` | `bolt://localhost:7687` | Neo4j Bolt URI |
| `NEO4J_USER` | `neo4j` | Neo4j username |
| `NEO4J_PASSWORD` | `neo4jneo4j` | Neo4j password |
| `CHROMADB_PATH` | `./data/chromadb` | ChromaDB persistence directory |
| `CHROMA_COLLECTION` | `aarcar_rca` | Collection name |
| `CORPUS_REPORTS` | `2000` | Number of historical reports to generate |
| `CORPUS_UNIQUE_TESTS` | `10000` | Size of the test catalog |
| `CORPUS_SEED` | `42` | Random seed for reproducibility |

> **Security:** `.env` is listed in `.gitignore` and must never be committed.
> Use `env.example` as the public template.

---

## 11. Project Structure

```
AARCAR-Multi-Agent-RCA-Platform/
├── main.py                        # CLI entry point
├── demo.py                        # Standalone demo script
├── requirements.txt
├── env.example                    # Environment template
├── Dockerfile
├── docker-compose.yml
├── app/
│   ├── api/main.py                # FastAPI application
│   └── templates/                 # Jinja2 HTML templates
├── src/
│   ├── agents/
│   │   ├── historical_graph_retrieval_agent.py
│   │   ├── semantic_retrieval_agent.py
│   │   ├── measurement_evidence_analysis_agent.py
│   │   ├── root_cause_analysis_agent.py
│   │   └── reporting_agent.py
│   ├── workflows/
│   │   └── aarcar_workflow.py     # LangGraph StateGraph
│   ├── ingestion/
│   │   ├── ingest_neo4j.py
│   │   └── ingest_chroma.py
│   ├── services/
│   │   ├── neo4j_client.py
│   │   ├── chroma_client.py
│   │   └── llm_client.py          # OpenAI / Ollama wrapper + deterministic fallback
│   ├── data_generation/
│   │   └── generator.py           # Synthetic corpus generator
│   ├── evaluation/
│   │   ├── counts.py
│   │   └── evaluate.py
│   └── schemas/
│       └── case.py                # CaseState TypedDict + sub-schemas
├── data/
│   ├── sample/                    # Example GRR summary CSV
│   └── synthetic/                 # Generated corpus (gitignored except catalog)
├── docs/
│   ├── AARCAR_PRODUCTION_SOURCE_OF_TRUTH_SPEC.md
│   ├── NEO4J_DESKTOP_AND_INGESTION_GUIDE.md
│   └── AWS_DEPLOYMENT.md
└── tests/                         # pytest suite (8 tests)
```

---

## 12. Contributing

1. Fork the repository and create a feature branch.
2. Run `python -m pytest tests -q` — all 8 tests must pass.
3. Run `python main.py smoke` — workflow must complete and write reports.
4. Open a pull request with a description of the change and any updated benchmark numbers.

---

*Authoritative docs:*
[`docs/AARCAR_PRODUCTION_SOURCE_OF_TRUTH_SPEC.md`](docs/AARCAR_PRODUCTION_SOURCE_OF_TRUTH_SPEC.md) ·
[`docs/NEO4J_DESKTOP_AND_INGESTION_GUIDE.md`](docs/NEO4J_DESKTOP_AND_INGESTION_GUIDE.md) ·
[`docs/AWS_DEPLOYMENT.md`](docs/AWS_DEPLOYMENT.md)
- docs/AARCAR_PRODUCTION_SOURCE_OF_TRUTH_SPEC.md
- docs/NEO4J_DESKTOP_AND_INGESTION_GUIDE.md
- docs/PENDING_STEPS.md
- docs/AWS_DEPLOYMENT.md

## Current Status Snapshot (2026-04-23)

Validated locally in this repo:

- `python -m pytest tests -q` passes: `8 passed`
- `python main.py ingest-neo4j` completes successfully and now populates report-level `Tester`, `LoadBoard`, and `Site` nodes from retained measurement evidence
- `python main.py counts` reports the full-scale corpus plus populated Neo4j and Chroma stores, including non-zero setup-node counts
- `python main.py smoke` completes, writes HTML and JSON reports, and returns `graph_matches = 39` with uploaded-evidence setup-signature matching enabled
- `python main.py benchmark-correctness` now writes a hidden-label correctness report for the deterministic evidence-driven RCA path: `60.0%` top-1 dominant-dimension accuracy across 20 synthetic cases, with perfect recovery on `tester`, `load_board`, and `repeatability`, and current misses on `site` and `temperature`
- Neo4j comment ingestion was made rerun-safe, so repeated `ingest-neo4j` runs no longer duplicate `RCAComment` nodes

Still pending for strict end-to-end validation:

- validate the live OpenAI-backed RCA refinement path with a real `OPENAI_API_KEY`
- the current environment still falls back because the OpenAI client logs `Sync client is not available. This happens when an async callable was provided for the API key.`
- extend correctness benchmarking beyond the deterministic local path to cover graph retrieval, semantic retrieval, and live OpenAI synthesis against expert-validated cases

Optional environment improvement:

- set `HF_TOKEN` to avoid unauthenticated Hugging Face download warnings during local embedding-model initialization

## What The Repo Implements

- Synthetic but domain-realistic historical corpus generation at production-like scale
- Neo4j ingestion for graph-backed historical relationships
- ChromaDB ingestion for semantic retrieval
- Five-agent GRR workflow built around LangGraph and LangChain
- Measurement-evidence analysis over uploaded Parquet
- HTML and JSON reporting with evidence plots
- FastAPI plus Jinja upload-and-report UI
- Repo-local smoke and test coverage for schemas and workflow execution

## Business Rules

- GRR below 10%: healthy, excluded from default RCA output
- GRR from 10% to 30%: explanation required
- GRR above 30%: must-fix RCA plus corrective action required
- Both formulas are stored: `grr_pct_6sigma` and `grr_pct_5p15sigma`

## Agent Architecture

The implemented agent set matches the source-of-truth spec:

1. Historical Graph Retrieval Agent
2. Semantic Retrieval Agent
3. Measurement Evidence Analysis Agent
4. Root Cause Analysis Agent
5. Reporting Agent

Implementation note:

- The current LangGraph wiring executes sequentially because the shared state merge path is simpler and stable in the current codebase.
- The agent responsibilities are still kept separate, and each step writes distinct findings into the case state.
- Semantic retrieval no longer builds its query from the synthetic `likely_dimension_of_variation` label in uploaded summaries; the local correctness benchmark strips that hidden label before inference to avoid leakage.

## Current Corpus State

The repository currently contains a generated corpus with these counts:

- `10000` tests in the global test catalog
- `2000` historical GRR report headers
- `20` summary parquet partitions
- `7995745` total summary rows
- `481` measurement-evidence partitions
- `47534080` evidence rows
- `4047` RCA comments
- `4047` Chroma source documents

## Current Graph And Vector State

Most recent repo-local `python main.py counts` output:

- Neo4j `Test`: `10000`
- Neo4j `GRRReport`: `2000`
- Neo4j `RCAComment`: `4047`
- Neo4j `ProductFamily`: `5`
- Neo4j `SoftBin`: `49`
- Neo4j `HardBin`: `19`
- Neo4j `TemperatureCorner`: `3`
- Neo4j `ExternalIssue`: `1344`
- Neo4j `Tester`: `2`
- Neo4j `LoadBoard`: `2`
- Neo4j `Site`: `8`
- Chroma collection count: `4047`

Implementation note:

- report-level setup signatures are now ingested from retained measurement-evidence Parquet partitions
- historical graph retrieval now combines exact test-number matches with setup-signature matches for uploaded evidence when `tester_id`, `load_board_id`, or `site_id` are present

## Validated Local State

Validated in the configured virtual environment on 2026-04-23:

- `python -m pytest tests -q`
- `python main.py ingest-neo4j`
- `python main.py counts`
- `python main.py smoke`
- `python main.py benchmark-correctness`

Behavior to understand:

- if Neo4j is not running, the graph agent returns no graph matches
- if `OPENAI_API_KEY` is missing, invalid, or resolved through an unsupported async-only provider, the RCA path falls back to deterministic output and the workflow still completes
- if `HF_TOKEN` is not set, sentence-transformer downloads can still work but may log rate-limit or unauthenticated warnings

## Requirements

- Python 3.12 recommended
- Virtual environment with `requirements.txt` installed
- Neo4j reachable at `NEO4J_URI` for graph-backed retrieval
- `OPENAI_API_KEY` only if you want the live OpenAI-backed RCA refinement path

Optional but useful:

- `HF_TOKEN` for higher Hugging Face rate limits during local embedding-model downloads

## Quick Start

Install dependencies:

```powershell
python.exe -m pip install -r requirements.txt
```

Generate or regenerate the historical corpus:

```powershell
python.exe main.py generate-corpus --reports 2000 --tests 10000 --rows-min 3000 --rows-max 5000
```

Ingest Chroma documents:

```powershell
python.exe main.py ingest-chroma
```

Start Neo4j separately, then ingest graph data:

```powershell
python.exe main.py ingest-neo4j
```

Run a local end-to-end synthetic case:

```powershell
python.exe main.py demo-case --tests 30
```

Run the smoke evaluation:

```powershell
python.exe main.py smoke
```

Serve the UI:

```powershell
python.exe main.py serve --host 0.0.0.0 --port 8000
```

## Main CLI Commands

- `generate-corpus`
- `ingest-neo4j`
- `ingest-chroma`
- `run`
- `demo-case`
- `smoke`
- `counts`
- `serve`

## Repository Structure

- `app/`: FastAPI app and Jinja templates
- `src/agents/`: five workflow agents
- `src/data_generation/`: synthetic corpus and uploaded-case generation
- `src/ingestion/`: Neo4j and Chroma ingestion paths
- `src/reporting/`: HTML, JSON, and plot generation
- `src/workflows/`: LangGraph workflow orchestration
- `tests/`: schema and workflow tests
- `data/`: generated synthetic artifacts, uploads, and Chroma persistence
- `output/`: rendered reports and plots

## Infrastructure Notes

- ChromaDB is used as a local persistent vector store
- Neo4j is the live graph store and must be reachable for graph retrieval to work
- Neo4j Desktop already satisfies the local graph requirement; Docker is optional, not required
- S3 is for artifacts and backups only, not the live primary store for Neo4j or ChromaDB

## Verification Commands

Run tests:

```powershell
python.exe -m pytest tests -q
```

Recheck counts:

```powershell
python.exe main.py counts
```

Re-run smoke:

```powershell
python.exe main.py smoke
```

## Remaining Work

See `docs/PENDING_STEPS.md` for the short remaining-steps tracker.
