# AARCAR Production Source of Truth Specification

Status: Active source of truth

Scope: This document defines the production-track build for AARCAR as a semiconductor GRR root cause analysis system. It is intended to be detailed enough for a large-context implementation agent to execute the project end to end with minimal ambiguity.

## 1. Project Identity

Project name:
AARCAR: Multi-Agent Graph-and-RAG GRR Root Cause Analysis System

Primary problem statement:
Build a production-track semiconductor GRR investigation system that ingests historical GRR reports, historical RCA comments, and structured test metadata into Neo4j and ChromaDB, then analyzes newly uploaded GRR reports and underlying measurement evidence to propose grounded root causes and recommended corrective actions.

Domain framing:
- GRR = Gage Repeatability and Reproducibility
- Focus = semiconductor post-silicon validation, test engineering, measurement system variation
- User outcome = upload a new GRR report and receive a grounded RCA with evidence, related historical cases, and recommended actions

No proof-of-concept language:
- This repo is to be treated as a production-track project
- Synthetic data is allowed
- Mock infrastructure is not allowed for the target build path
- Neo4j, ChromaDB, agents, LLM calls, report generation, and UI must all run for real

## 2. Business Goal

The system must help engineers investigate tests with problematic GRR by combining:
- Historical graph relationships from Neo4j
- Semantic similarity from ChromaDB
- Direct analysis of the uploaded GRR report
- Direct analysis of the measurement evidence Parquet used to generate the GRR report
- Final reasoning and summarization by an LLM

Primary business use cases:
1. For GRR above 30%, provide likely root cause, supporting evidence, and recommended corrective action.
2. For GRR between 10% and 30%, provide likely explanation and supporting evidence.
3. For GRR below 10%, do not generate RCA unless explicitly requested.

## 3. Decision Rules

Operational rules for MVP:
- GRR below 10%: healthy, excluded from default RCA output
- GRR from 10% to 30%: explanation required
- GRR above 30%: must-fix class, RCA plus corrective action required

Stored formulas:
- grr_pct_6sigma = 6 * sigma / (USL - LSL) * 100
- grr_pct_5p15sigma = 5.15 * sigma / (USL - LSL) * 100

Future stricter policy support:
- strict_warning_threshold_5p15 = 25%
- This stricter threshold is stored and supported in schemas but is not the default decision rule for MVP

## 4. Minimum Viable Product (MVP)

MVP = Minimum Viable Product

MVP for this project means:
- real local or cloud infrastructure
- real ingestion into Neo4j and ChromaDB
- real upload flow for new reports
- real agent workflow execution
- real LLM synthesis
- real HTML report generation
- synthetic but domain-realistic historical data

MVP is not a toy demo. MVP is the smallest production-track slice that solves the actual problem end to end.

## 5. Target End-to-End Workflow

1. Historical corpus generation
2. Historical data storage in Parquet and JSONL
3. Historical metadata and RCA relationships loaded into Neo4j
4. Historical RCA documents and report narratives loaded into ChromaDB
5. User uploads a new GRR report in CSV or Parquet
6. User optionally uploads the measurement evidence Parquet used to generate that report
7. Historical Graph Retrieval Agent retrieves related tests and resolved root causes from Neo4j
8. Semantic Retrieval Agent retrieves similar historical GRR and RCA narratives from ChromaDB
9. Measurement Evidence Analysis Agent analyzes the uploaded report and evidence Parquet directly
10. Root Cause Analysis Agent receives normalized findings from all preceding agents and generates the final RCA
11. Reporting Agent generates an HTML report with evidence tables and plots
12. System stores the case output for audit and future retrieval

## 6. Agent Architecture

Use full names only.

### 6.1 Historical Graph Retrieval Agent

Responsibilities:
- query Neo4j using test number and test name
- retrieve historically related tests, RCA outcomes, load board patterns, tester patterns, site patterns, temperature patterns, and issue references
- surface related must-fix cases and explanation-only cases

Inputs:
- uploaded report summary rows
- test number
- test name
- optional product, tester, load board, site, temperature metadata

Outputs:
- related_tests
- related_root_causes
- related_corrective_actions
- related_issue_references
- graph_confidence_signals

LLM usage:
- no LLM required
- deterministic graph traversal only

### 6.2 Semantic Retrieval Agent

Responsibilities:
- query ChromaDB for similar historical GRR reports and RCA text
- retrieve semantically similar comments, closure notes, and historical summaries

Inputs:
- normalized query text built from uploaded report and selected flagged rows

Outputs:
- top_k_similar_reports
- top_k_similar_rca_comments
- semantic_confidence_signals

LLM usage:
- no LLM required
- embedding plus ranking only

### 6.3 Measurement Evidence Analysis Agent

Responsibilities:
- analyze the uploaded GRR summary report directly
- analyze the underlying measurement evidence Parquet directly
- compute setup deltas across tester, load board, site, room, hot, and cold
- detect missing limits, missing metadata, outliers, abnormal bin shifts, site imbalance, temperature drift, and repeatability versus reproducibility patterns

Important definition:
- Measurement evidence Parquet means the Parquet used to generate the GRR report. No extra synthetic file type is required beyond the summary report and the underlying evidence Parquet.

Inputs:
- uploaded summary report
- uploaded evidence Parquet

Outputs:
- flagged_tests_analysis
- setup_effects
- temperature_effects
- repeatability_findings
- reproducibility_findings
- missing_data_findings
- evidence_confidence_signals

LLM usage:
- no LLM required for core logic
- all calculations should be deterministic and auditable

### 6.4 Root Cause Analysis Agent

Responsibilities:
- take normalized findings from all other agents
- rank likely causes
- provide one or more root cause hypotheses
- provide corrective actions for GRR above 30%
- provide explanation for GRR from 10% to 30%
- generate explicit confidence and caveats

Inputs:
- graph findings
- semantic findings
- measurement evidence findings
- thresholds and business rules

Outputs:
- final_root_cause_summary
- ranked_hypotheses
- recommendations
- confidence_score
- missing_information_notes

LLM usage:
- yes
- this is the primary LLM reasoning layer

### 6.5 Reporting Agent

Responsibilities:
- generate user-facing HTML report
- build summary tables
- include plots and evidence sections
- present graph matches, semantic matches, and measurement evidence findings clearly

Inputs:
- outputs from all agents

Outputs:
- HTML report
- JSON export
- optional markdown or plain-text summary

LLM usage:
- optional light LLM usage for concise executive summary
- most formatting should be deterministic

## 7. LLM Strategy

Not every agent should use an LLM.

Recommended usage:
- Historical Graph Retrieval Agent: deterministic
- Semantic Retrieval Agent: deterministic retrieval
- Measurement Evidence Analysis Agent: deterministic statistics and rule-based analysis
- Root Cause Analysis Agent: LLM-driven reasoning
- Reporting Agent: deterministic formatting, optional LLM summary polish

Recommended initial LLM provider:
- OpenAI GPT-4o-mini for early build velocity

Planned later option:
- Llama-3-8B-Instruct over the RCA corpus, especially if local or self-hosted inference becomes desirable

LangChain usage:
- prompt templates
- structured output parsing
- retriever wrappers where useful
- LLM call abstraction for the Root Cause Analysis Agent and optional Reporting Agent

LangGraph usage:
- workflow orchestration
- shared state
- routing based on evidence availability
- optional concurrent execution for graph retrieval and semantic retrieval

## 8. Historical Corpus Size and Distribution

Initial historical corpus size:
- 2000 historical GRR reports

Later stress test target:
- 5000 historical GRR reports

Global test catalog size:
- 10000 unique tests

Tests per report:
- 3000 to 5000 summary rows per report

Site count:
- 8 sites in MVP

Temperature corners:
- room
- hot
- cold

Repeats:
- primarily 2 repeats
- approximately 25% of cases use 3 repeats

Devices per report:
- variable, approximately 96 to 384
- centered around 192 to 384 depending on study type

Report severity mix:
- healthy but still uploaded: rare, not central to RCA corpus
- explanation class: many, where 10% <= GRR <= 30%
- must-fix class: many, where GRR > 30%

Expected flagged counts per report:
- tests with GRR above 30%: variable, approximately 40 to 250, with rare cases reaching 300+
- tests with GRR from 10% to 30%: variable, approximately 80 to 400+

Below 10% tests:
- present in the summary for realism
- excluded from default RCA generation

## 9. Historical Data Types to Generate

### 9.1 Global test catalog

Generate one canonical test catalog with fields:
- test_number
- test_name
- product_family
- test_group
- measurement_unit
- LSL
- USL
- soft_bin
- hard_bin
- description

File:
- data/synthetic/catalog/test_catalog.parquet

### 9.2 Historical report header table

One row per historical report.

Fields:
- report_id
- product_family
- report_type
- creation_date
- study_scope
- device_count
- site_count
- temperature_corners
- repeat_count
- tester_count
- load_board_count
- dominant_problem_class
- external_issue_reference

File:
- data/synthetic/historical/report_headers.parquet

### 9.3 Historical report summary rows

One row per report_id plus test_number.

Fields:
- report_id
- test_number
- test_name
- soft_bin
- hard_bin
- LSL
- USL
- sigma_estimate
- grr_pct_6sigma
- grr_pct_5p15sigma
- classification_band
- likely_dimension_of_variation
- known_issue_reference
- needs_rca

Files:
- data/synthetic/historical/report_summary/report_summary_*.parquet

Partitioning:
- partition by report_date or batch_id
- optionally by product_family

### 9.4 Historical RCA comments and closure notes

Variable text length is required because users write differently.

Text categories:
- short engineer note: 10 to 40 words
- standard RCA comment: 40 to 150 words
- detailed closure note: 150 to 300 words
- optional external issue reference such as GitHub issue URL

Fields:
- report_id
- test_number
- issue_reference
- symptom_text
- suspected_cause_text
- confirmed_root_cause_text
- corrective_action_text
- preventive_action_text
- owner_note_text

Files:
- data/synthetic/historical/rca_comments/rca_comments.jsonl
- data/synthetic/historical/rca_comments/rca_comments.parquet

### 9.5 Historical measurement evidence

Historical full raw evidence is optional for every report because it is large. The required design is:
- summary report exists for all 2000 reports
- detailed measurement evidence exists for a selected subset of reports and for any new uploaded report

Historical detailed evidence retention target:
- detailed measurement evidence retained for approximately 20% to 30% of historical reports

Fields at measurement row level:
- report_id
- device_id
- product_family
- tester_id
- load_board_id
- site_id
- temp_corner
- repeat_index
- test_number
- test_name
- measured_value
- LSL
- USL
- soft_bin
- hard_bin
- timestamp
- setup_type

Files:
- data/synthetic/historical/measurement_evidence/report_id=<id>/measurements.parquet

### 9.6 Uploaded report inputs

User-provided runtime inputs:
- uploads/report_summary.csv or .parquet
- uploads/measurement_evidence.parquet

These become the primary current-case evidence for the Measurement Evidence Analysis Agent.

## 10. Study Types to Model

The synthetic corpus must include these study types:

### 10.1 Mini report

Meaning:
- same setup
- run1 and run2 only
- mostly repeatability signal

### 10.2 Tester-to-Tester study

Meaning:
- tester 1 run1 and run2
- tester 2 run1 and run2
- same devices and same test scope
- captures repeatability and reproducibility

### 10.3 Load Board-to-Load Board study

Meaning:
- load board A run1 and run2
- load board B run1 and run2
- same tester and same devices

### 10.4 Site-to-Site study

Meaning:
- 8-site configurations in MVP
- evaluate site imbalance and site-specific spread

### 10.5 Mixed composite study

Meaning:
- includes tester, load board, site, and temperature influences together
- use sparingly for realism and stress testing

## 11. Missing Data, Noise, and Failure Modes to Simulate

Required synthetic realism features:
- noisy measurements
- outliers
- missing LSL or USL
- missing test names
- inconsistent soft_bin and hard_bin mapping
- missing site rows
- missing repeats
- temperature drift
- tester bias
- load board bias
- site bias
- calibration drift
- mixed-cause failures
- known issues with issue references

## 12. Plot Generation Requirements

Plots are evidence and presentation artifacts. Numeric analysis remains the source of truth.

Do not make CNN-based image analysis a first-phase dependency.

Generate these plots from the evidence Parquet:
- cumulative distribution by setup
- boxplot by tester
- boxplot by load board
- boxplot by site
- room versus hot versus cold delta plots
- run1 versus run2 scatter
- limit overlay plots
- per-test GRR ranking bar charts
- site heatmap

Storage:
- data/synthetic/historical/plots/report_id=<id>/*.png
- data/uploads/plots/case_id=<id>/*.png

The Reporting Agent must embed the plot paths into the HTML report.

## 13. Neo4j Graph Model

Required node labels:
- Test
- GRRReport
- RCAComment
- Tester
- LoadBoard
- Site
- TemperatureCorner
- ProductFamily
- SoftBin
- HardBin
- ExternalIssue

Required relationships:
- (GRRReport)-[:CONTAINS_TEST]->(Test)
- (GRRReport)-[:ASSOCIATED_WITH]->(ProductFamily)
- (GRRReport)-[:HAS_RCA]->(RCAComment)
- (RCAComment)-[:REFERENCES_ISSUE]->(ExternalIssue)
- (GRRReport)-[:OBSERVED_ON_TESTER]->(Tester)
- (GRRReport)-[:OBSERVED_ON_LOAD_BOARD]->(LoadBoard)
- (GRRReport)-[:OBSERVED_AT_SITE]->(Site)
- (GRRReport)-[:OBSERVED_AT_TEMP]->(TemperatureCorner)
- (Test)-[:AFFECTS_SOFT_BIN]->(SoftBin)
- (Test)-[:AFFECTS_HARD_BIN]->(HardBin)
- (Test)-[:SIMILAR_TO]->(Test)
- (RCAComment)-[:ROOT_CAUSE_FOR]->(Test)

Neo4j query priorities:
1. exact test number matches
2. exact test name matches
3. same product family plus same test group
4. same tester, load board, or site failure signatures
5. linked issue references

## 14. ChromaDB Document Model

Primary document classes:
- historical GRR summary narrative
- RCA comment narrative
- closure summary narrative
- issue-linked known-problem narrative

Each document must include metadata:
- report_id
- test_number
- test_name
- product_family
- classification_band
- grr_pct_6sigma
- grr_pct_5p15sigma
- tester_ids
- load_board_ids
- site_count
- temp_corners
- external_issue_reference

Document storage path before ingestion:
- data/synthetic/chroma_docs/chroma_docs.jsonl

Default top_k retrieval:
- 5 to 10 similar documents

## 15. Project Structure Target

Update the existing repo in place. Do not create a replacement repo.

Target structure:

```text
AARCAR-Multi-Agent-RCA-Platform/
├── docs/
│   ├── AARCAR_PRODUCTION_SOURCE_OF_TRUTH_SPEC.md
│   ├── AARCAR_MASTER_BUILD_PROMPT.txt
│   └── images/
├── data/
│   ├── synthetic/
│   │   ├── catalog/
│   │   ├── historical/
│   │   │   ├── report_headers/
│   │   │   ├── report_summary/
│   │   │   ├── measurement_evidence/
│   │   │   ├── rca_comments/
│   │   │   └── plots/
│   │   ├── chroma_docs/
│   │   └── neo4j_exports/
│   ├── uploads/
│   │   ├── summaries/
│   │   ├── measurement_evidence/
│   │   └── plots/
│   └── processed/
├── notebooks/
│   ├── 01_corpus_generation_validation.ipynb
│   └── 02_retrieval_and_rca_evaluation.ipynb
├── src/
│   ├── agents/
│   │   ├── historical_graph_retrieval_agent.py
│   │   ├── semantic_retrieval_agent.py
│   │   ├── measurement_evidence_analysis_agent.py
│   │   ├── root_cause_analysis_agent.py
│   │   └── reporting_agent.py
│   ├── workflows/
│   │   └── aarcar_workflow.py
│   ├── ingestion/
│   ├── schemas/
│   ├── services/
│   ├── reporting/
│   ├── ui/
│   ├── data_generation/
│   └── evaluation/
├── app/
│   ├── api/
│   └── templates/
├── output/
└── README.md
```

## 16. UI and API

Recommended implementation:
- FastAPI backend
- Jinja templates for upload and report pages
- HTML report rendering

Why this path:
- fast to implement
- Python-only stack
- production-deployable on AWS with containers
- simpler than introducing a separate frontend framework initially

Primary UI workflow:
1. user opens upload page
2. user uploads GRR report CSV or Parquet
3. user uploads measurement evidence Parquet optionally
4. backend validates schema
5. agents run
6. HTML report page is generated and displayed
7. report can be downloaded as HTML and JSON

Core API endpoints:
- POST /api/v1/cases
- GET /api/v1/cases/{case_id}
- GET /api/v1/cases/{case_id}/report
- GET /api/v1/cases/{case_id}/json
- POST /api/v1/ingest/historical
- GET /health

## 17. Expected HTML Report Sections

Required report sections:
- executive summary
- GRR classification summary
- tests with GRR above 30%
- tests with GRR from 10% to 30%
- top root cause hypotheses
- historical graph matches
- semantic similarity matches
- measurement evidence findings
- generated plots
- recommendations
- missing data and caveats
- issue references
- audit metadata

## 18. Storage Rules

Local development storage:
- Parquet and JSONL on local disk
- Neo4j local instance with persistent volume
- ChromaDB local persistent path

AWS storage rules:
- S3 is for source Parquet, generated reports, plots, exports, and backups
- S3 is not the live primary store for Neo4j
- S3 is not the live primary store for ChromaDB

Recommended AWS layout:
- S3: historical corpus, uploads, generated reports, plot artifacts, backup snapshots
- Neo4j: AuraDB if allowed, otherwise EC2 or ECS with attached EBS volumes
- ChromaDB: ECS or EC2 with attached EBS volume for live persistent store
- FastAPI UI: ECS Fargate or App Runner
- Static assets if needed: S3 plus CloudFront

## 19. LangGraph Workflow Definition

Workflow order:
1. initialize case state
2. Historical Graph Retrieval Agent
3. Semantic Retrieval Agent
4. Measurement Evidence Analysis Agent
5. evidence aggregation step
6. Root Cause Analysis Agent
7. Reporting Agent

Routing logic:
- Historical Graph Retrieval Agent and Semantic Retrieval Agent may run concurrently
- Measurement Evidence Analysis Agent always runs when evidence Parquet exists
- Root Cause Analysis Agent always consumes normalized findings from all available agents
- Reporting Agent always runs at the end

## 20. Build Phases

### Phase 1: source-of-truth and schemas
- finalize schemas
- finalize agent contracts
- finalize project structure

### Phase 2: synthetic corpus generation
- generate test catalog
- generate 2000 historical reports
- generate RCA comments
- generate plots
- generate partial detailed measurement evidence corpus

### Phase 3: ingestion
- ingest Neo4j graph
- ingest ChromaDB documents
- verify counts and queryability

### Phase 4: agent build
- implement all five agents
- implement LangGraph workflow
- implement evidence aggregation

### Phase 5: UI and reporting
- build upload page
- build HTML report page
- build JSON export

### Phase 6: evaluation
- run upload scenarios
- validate graph retrieval
- validate semantic retrieval
- validate report quality

### Phase 7: AWS deployment
- containerize app
- configure S3 storage
- deploy live services

## 21. Acceptance Criteria

The project is considered implementation-ready when:
- source-of-truth schemas are fixed
- synthetic corpus generation is reproducible
- Neo4j and ChromaDB ingestion scripts work
- user can upload a new report and receive a completed HTML report
- system handles both explanation-class and must-fix-class tests correctly
- the Root Cause Analysis Agent always references evidence from graph, semantic, or measurement analysis when available

The project is considered production-track complete when:
- all five agents run against real infrastructure
- upload to report flow is stable
- output is auditable
- corpus and deployment are repeatable

## 22. Default Assumptions for Immediate Implementation

If an implementation agent needs defaults and the user has not answered further questions, use:
- OpenAI GPT-4o-mini as initial LLM
- LangGraph for orchestration
- LangChain for prompt and output handling
- FastAPI plus Jinja UI
- Neo4j local or AuraDB
- ChromaDB local persistent store
- S3 for artifacts and backups only

## 23. Master Implementation Prompt

The following prompt is the operational handoff prompt for a large-context coding agent.

---

You are implementing AARCAR as a production-track semiconductor GRR root cause analysis system inside the existing repository only. Do not create a replacement repository. The source of truth is this spec file.

Project goal:
Build a working end-to-end system that ingests 2000 synthetic but realistic historical GRR reports, historical RCA comments, and structured test metadata into Neo4j and ChromaDB. Then build a live workflow where a user uploads a new GRR report in CSV or Parquet and optionally uploads the underlying measurement evidence Parquet used to generate that report. The system must run a multi-agent workflow using LangGraph and LangChain, retrieve historical relationships from Neo4j, retrieve semantic matches from ChromaDB, analyze the uploaded measurement evidence directly, then generate a grounded RCA and an HTML report.

Mandatory business rules:
- GRR below 10%: healthy, exclude from default RCA output
- GRR from 10% to 30%: generate explanation
- GRR above 30%: generate must-fix RCA plus corrective action
- Store both 6-sigma and 5.15-sigma GRR formulas using USL and LSL

Mandatory agent set:
- Historical Graph Retrieval Agent
- Semantic Retrieval Agent
- Measurement Evidence Analysis Agent
- Root Cause Analysis Agent
- Reporting Agent

Mandatory technology:
- Python
- LangGraph
- LangChain
- Neo4j
- ChromaDB
- pandas and NumPy
- FastAPI plus Jinja templates
- Parquet and JSONL for data artifacts

Mandatory corpus design:
- 2000 historical GRR reports initially
- later scalable to 5000
- 10000 unique tests in the global test catalog
- 3000 to 5000 summary rows per report
- 8-site cases in MVP
- room, hot, cold corners
- mostly 2 repeats, some 3 repeats
- variable RCA comment lengths
- GitHub issue references supported

Required implementation outputs:
1. canonical schemas for test catalog, report headers, report summary rows, RCA comments, and measurement evidence
2. synthetic data generation pipeline
3. Neo4j ingestion pipeline
4. ChromaDB ingestion pipeline
5. LangGraph multi-agent workflow
6. upload UI
7. HTML report generation
8. evaluation notebook or script for retrieval and RCA validation
9. container-ready app and AWS deployment notes

Important implementation rules:
- synthetic data is allowed; mock infrastructure is not allowed for the target flow
- do not treat this as a proof of concept
- the Measurement Evidence Analysis Agent must analyze the uploaded report and measurement evidence Parquet deterministically
- the Root Cause Analysis Agent is the main LLM reasoning layer
- the Reporting Agent formats all outputs into an HTML report with tables and plots
- store large artifacts in data/ according to the project structure defined in the source-of-truth spec
- use the existing repository and refactor in place

Deliver work in this order:
1. schemas and data model
2. synthetic corpus generation
3. ingestion into Neo4j and ChromaDB
4. agent implementation
5. FastAPI UI and report generation
6. evaluation and validation
7. AWS deployment packaging

Definition of done:
- a user can upload a new GRR report and optionally its measurement evidence Parquet
- the system runs all agents
- the system returns a grounded HTML report using Neo4j, ChromaDB, measurement evidence analysis, and LLM synthesis
- the repo is consistent with the spec and ready for resume use

---

## 24. Non-Blocking Open Questions

No blocking questions remain for the build spec.

Only future implementation choices may need confirmation:
- whether to use OpenAI first or move immediately to Llama-3-8B
- whether Neo4j should run on AuraDB or self-hosted EC2/ECS
- whether the first deployment target should be App Runner or ECS Fargate
