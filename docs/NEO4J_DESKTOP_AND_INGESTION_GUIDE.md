# AARCAR Neo4j Desktop And Ingestion Guide

This guide covers the working local Neo4j Desktop path for AARCAR and the exact graph model currently implemented in the repo.

## Current Local Status (2026-04-23)

This repository has already been validated locally against Neo4j Desktop:

- `python main.py ingest-neo4j` completed successfully
- `python main.py counts` returned populated graph counts
- Neo4j Browser visualization is working
- Docker is optional, not required, for the local graph path
- repeated Neo4j ingests no longer duplicate `RCAComment` nodes

Most recent repo-local graph counts:

- `Test`: `10000`
- `GRRReport`: `2000`
- `RCAComment`: `4047`
- `ProductFamily`: `5`
- `SoftBin`: `49`
- `HardBin`: `19`
- `TemperatureCorner`: `3`
- `ExternalIssue`: `1344`
- `Tester`: `2`
- `LoadBoard`: `2`
- `Site`: `8`

## Implemented Node And Relationship Model

Current node labels in the live graph:

- `Test`
- `GRRReport`
- `RCAComment`
- `ProductFamily`
- `SoftBin`
- `HardBin`
- `TemperatureCorner`
- `ExternalIssue`
- `Tester`
- `LoadBoard`
- `Site`

Current relationships created by repo ingestion:

- `(Test)-[:BELONGS_TO]->(ProductFamily)`
- `(Test)-[:AFFECTS_SOFT_BIN]->(SoftBin)`
- `(Test)-[:AFFECTS_HARD_BIN]->(HardBin)`
- `(GRRReport)-[:ASSOCIATED_WITH]->(ProductFamily)`
- `(GRRReport)-[:OBSERVED_AT_TEMP]->(TemperatureCorner)`
- `(GRRReport)-[:REFERENCES_ISSUE]->(ExternalIssue)`
- `(GRRReport)-[:OBSERVED_ON_TESTER]->(Tester)`
- `(GRRReport)-[:OBSERVED_ON_LOAD_BOARD]->(LoadBoard)`
- `(GRRReport)-[:OBSERVED_AT_SITE]->(Site)`
- `(GRRReport)-[:CONTAINS_TEST]->(Test)` with GRR metrics and classification properties on the relationship
- `(GRRReport)-[:HAS_RCA]->(RCAComment)`
- `(RCAComment)-[:ROOT_CAUSE_FOR]->(Test)`
- `(RCAComment)-[:REFERENCES_ISSUE]->(ExternalIssue)`

Implementation note:

- setup nodes are currently modeled at the report level, derived from retained measurement-evidence Parquet partitions
- that is enough for setup-signature retrieval by tester, load board, and site
- finer per-test setup relationships are optional future enrichment, not a current gap

## Minimal Neo4j Desktop Setup

For the normal local AARCAR path, you do not need extra Neo4j setup beyond one working local DBMS.

You do not need to:

- create a separate Neo4j user
- create a separate database
- import CSV manually
- create constraints manually

You do need:

1. one local DBMS
2. that DBMS started
3. the default `neo4j` username
4. the correct password in `.env`
5. Bolt exposed on the configured port, usually `localhost:7687`

## Recommended Desktop Configuration

One-time setup:

1. Open Neo4j Desktop.
2. Create a local DBMS.
3. Use a simple name such as `aarcar-local`.
4. Choose a Neo4j 5.x version.
5. Keep the default username `neo4j`.
6. Set a password and remember it.
7. Start the DBMS.
8. Confirm the Bolt address is `localhost:7687` unless you intentionally changed it.

Database guidance:

- keep the default database `neo4j`
- do not create a custom database unless you also change the code to target it explicitly

## Repo Configuration

Create a `.env` file in the repo root by copying `env.example`.

Minimum graph-related values:

```env
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_actual_desktop_password
CHROMADB_PATH=./data/chromadb
CHROMA_COLLECTION=aarcar_rca
```

Important:

- `NEO4J_PASSWORD` must match the password you chose in Neo4j Desktop
- the repo currently assumes the default database unless you change the code

## Manual Workflow

### Step 1: Start Neo4j Desktop DBMS

In Neo4j Desktop:

1. open the DBMS
2. click Start
3. wait until the status is green

### Step 2: Verify In Neo4j Browser

Open Neo4j Browser and run:

```cypher
SHOW DATABASES;
```

You should see the default `neo4j` database online.

Optional quick check:

```cypher
RETURN 1 AS ok;
```

### Step 3: Run Repo Ingestion

From the repo root:

```powershell
python main.py ingest-neo4j
```

### Step 4: Recheck Counts

```powershell
python main.py counts
```

Expected outcome:

- Neo4j counts are populated for the full graph model, including `Tester`, `LoadBoard`, and `Site`
- Chroma collection count is populated if `ingest-chroma` was already run

### Step 5: Visualize In Neo4j Browser

Useful graph query:

```cypher
MATCH (g:GRRReport)-[:HAS_RCA]->(c:RCAComment)-[:ROOT_CAUSE_FOR]->(t:Test)
RETURN g, c, t
LIMIT 50;
```

Useful setup query:

```cypher
MATCH (g:GRRReport)-[:OBSERVED_ON_TESTER]->(tester:Tester)
OPTIONAL MATCH (g)-[:OBSERVED_ON_LOAD_BOARD]->(lb:LoadBoard)
OPTIONAL MATCH (g)-[:OBSERVED_AT_SITE]->(site:Site)
RETURN g, tester, lb, site
LIMIT 50;
```

## Useful Cypher Queries

Basic counts:

```cypher
MATCH (n) RETURN count(n) AS total_nodes;
```

```cypher
MATCH ()-[r]->() RETURN count(r) AS total_relationships;
```

```cypher
MATCH (r:GRRReport) RETURN count(r) AS reports;
```

```cypher
MATCH (t:Test) RETURN count(t) AS tests;
```

```cypher
MATCH (c:RCAComment) RETURN count(c) AS rca_comments;
```

```cypher
MATCH (tester:Tester) RETURN count(tester) AS testers;
```

```cypher
MATCH (lb:LoadBoard) RETURN count(lb) AS load_boards;
```

```cypher
MATCH (site:Site) RETURN count(site) AS sites;
```

Graph visualization queries:

```cypher
MATCH (g:GRRReport)-[rel:CONTAINS_TEST]->(t:Test)
RETURN g, rel, t
LIMIT 50;
```

```cypher
MATCH (c:RCAComment)-[rel:ROOT_CAUSE_FOR]->(t:Test)
RETURN c, rel, t
LIMIT 50;
```

```cypher
MATCH (t:Test)-[:BELONGS_TO]->(p:ProductFamily)
RETURN t, p
LIMIT 50;
```

```cypher
MATCH (g:GRRReport)-[:REFERENCES_ISSUE]->(i:ExternalIssue)
RETURN g, i
LIMIT 50;
```

```cypher
MATCH (g:GRRReport)-[:OBSERVED_ON_TESTER]->(tester:Tester)
MATCH (g)-[:HAS_RCA]->(c:RCAComment)-[:ROOT_CAUSE_FOR]->(t:Test)
RETURN tester, g, c, t
LIMIT 50;
```

Tabular inspection:

```cypher
MATCH (g:GRRReport)-[rel:CONTAINS_TEST]->(t:Test)
RETURN g.report_id AS report_id,
       t.test_number AS test_number,
       t.test_name AS test_name,
       rel.grr_pct_6sigma AS grr_pct_6sigma,
       rel.classification_band AS band,
       rel.likely_dimension_of_variation AS dimension
ORDER BY rel.grr_pct_6sigma DESC
LIMIT 25;
```

## Troubleshooting

### `Connection refused`

This means Neo4j is not running at the configured host and port.

Action:

1. start the DBMS in Neo4j Desktop
2. confirm the Bolt address
3. rerun `python main.py counts`

### `Unauthorized due to authentication failure`

This means Neo4j is reachable, but the password in `.env` does not match the Desktop password.

Action:

1. open `.env`
2. set `NEO4J_PASSWORD` to the actual Desktop password
3. rerun `python main.py ingest-neo4j`

### `Tester`, `LoadBoard`, or `Site` counts are `0`

This is no longer expected after a successful ingest.

Likely causes:

1. `python main.py ingest-neo4j` did not finish successfully
2. retained historical evidence partitions were missing or unreadable
3. you are looking at a different Neo4j database than the one configured in `.env`

### `RCAComment` count grows every time you rerun ingest

This should no longer happen in the current repo state.

Action:

1. pull the latest repo changes
2. rerun `python main.py ingest-neo4j`
3. rerun `python main.py counts`

## Reset And Re-Ingest

If you want a clean reload, run this in Neo4j Browser:

```cypher
MATCH (n)
DETACH DELETE n;
```

Then rerun:

```powershell
python main.py ingest-neo4j
python main.py counts
```

## Automation Options

Option 1: Desktop plus repo commands

```powershell
python main.py ingest-neo4j
python main.py counts
python main.py demo-case --tests 30
```

Option 2: Desktop plus helper script

- use `scripts/run_local_ingestion.ps1` after the Desktop DBMS is already running

Option 3: Headless local runtime

- Docker Compose
- local Neo4j Server installation
- Neo4j AuraDB

Docker is only needed if you want a containerized local graph runtime. It is not required when Neo4j Desktop is already working.
