# AWS Deployment Notes

AARCAR is container-ready. This document summarizes the recommended AWS
deployment pattern per the source-of-truth spec (section 18).

## Storage rules

- **S3** is used ONLY for:
  - source Parquet (historical corpus backup)
  - generated HTML / JSON reports
  - plot artifacts
  - corpus snapshots
- **S3 is NOT** the live primary store for Neo4j or ChromaDB.
- Neo4j and ChromaDB must run as live services with attached EBS volumes
  (or Neo4j AuraDB if allowed).

## Recommended AWS layout

| Layer            | Service                                     |
| ---------------- | ------------------------------------------- |
| FastAPI UI       | ECS Fargate or AWS App Runner               |
| Neo4j            | AuraDB (preferred) OR EC2/ECS + EBS         |
| ChromaDB         | ECS/EC2 + EBS (persistent path `/data/chromadb`) |
| Reports / plots  | S3 + optional CloudFront                    |
| Uploads          | S3 (presigned PUT) then copied into app     |
| Secrets          | AWS Secrets Manager (OPENAI_API_KEY etc.)   |
| Logs             | CloudWatch Logs                             |

## Container

```bash
# build
docker build -t aarcar:latest .

# run locally with neo4j via compose
docker compose up -d
```

## Deploy (ECS Fargate sketch)

1. Push image to ECR:
   ```bash
   aws ecr create-repository --repository-name aarcar
   docker tag aarcar:latest <acct>.dkr.ecr.<region>.amazonaws.com/aarcar:latest
   docker push <acct>.dkr.ecr.<region>.amazonaws.com/aarcar:latest
   ```
2. Create ECS task definition with env vars pulled from Secrets Manager:
   - `OPENAI_API_KEY`
   - `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD`
   - `CHROMADB_PATH=/mnt/aarcar/chromadb` (EFS mount)
3. Mount EFS volume for `CHROMADB_PATH` and `/app/data`.
4. Put an Application Load Balancer in front of the service.
5. Give the task role permission to read/write the S3 reports bucket.
6. Boot flow on first deploy:
   ```bash
   python main.py generate-corpus --reports 2000
   python main.py ingest-neo4j
   python main.py ingest-chroma
   ```
   (or run as a one-shot ECS task).

## Scaling knobs

- ChromaDB: move to HNSW + run on separate ECS task when collection > 1M docs.
- Neo4j: move to AuraDB Professional for HA + backups.
- LLM: swap `LLM_PROVIDER=ollama` + Llama-3-8B-Instruct on a GPU EC2 once
  latency / cost pressure warrants leaving OpenAI.
