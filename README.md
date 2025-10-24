# Jira Async Scraper

A high-performance, platform-independent async scraper for extracting public issue data from Apache Jira projects and transforming it into a structured JSONL suitable for LLM training.


## Features

- Async scraping of multiple Apache Jira projects with **parallel issue fetching**  
- **Incremental updates**: only fetch issues updated since last run  
- **SQLite checkpoint & deduplication** for resumable runs  
- **Platform-independent SSL verification** using `certifi`  
- **Structured JSONL output** ready for LLM training  
- **Detailed logging** for project, page, and issue-level progress  
- **Rate-limited and burstable requests** to avoid API throttling  
- Handles retries, HTTP 429/5xx responses, malformed data, and SSL errors  

---

## Setup Instructions
  ## Install Dependencies
  ```bash
  pip install -r requirements.txt
  ```
  
  ## Run Scraper
  ```bash
  python main.py
  ```
---
## Edge Cases

- **HTTP Errors:** retries 429, 5xx errors with exponential backoff; logs failures  
- **SSL Verification Failures:** handled with `certifi` CA bundle  
- **Malformed or Empty Data:** skips issues with missing keys or description  
- **Deduplication & Resumable Runs:** skips previously saved issues using key+hash; updates `last_updated` checkpoint  
- **Rate Limiting:** token bucket enforces requests/sec with burst support  
- **Platform Independence:** works across macOS, Linux, Windows without manual SSL setup  

---

## Optimization Decisions

- **Parallel issue fetching:** fetch multiple issue details concurrently per page  
- **Large page size (maxResults=100):** reduces number of HTTP requests  
- **Burstable token bucket:** allows short bursts without hitting rate limits  
- **Incremental scraping:** avoids redundant network calls  
- **Async I/O for storage:** writing JSONL and SQLite does not block the event loop  
- **Detailed logging:** enables easy monitoring of progress and troubleshooting  
---

## Project Architecture

```mermaid
+----------------------+
|      main.py         |
|  Entry Point / CLI   |
+----------+-----------+
           |
           v
+----------------------+
|    JiraScraper       |
|  Async Scraper Class |
+----------+-----------+
           |
           |  Uses Semaphore + TokenBucket
           v
+----------------------+
| aiohttp.ClientSession|
|  (SSL with certifi)  |
+----------+-----------+
           |
           |  Async HTTP Requests (Pages & Issues)
           v
+----------------------+
|     Jira REST API    |
|  (projects: HADOOP, |
|   KAFKA, ZOOKEEPER) |
+----------+-----------+
           |
           |  JSON Responses
           v
+----------------------+
|  Issue Processor     |
|  - Extract metadata  |
|  - Strip HTML        |
|  - Summarize desc    |
|  - Classification    |
|  - QnA derivation    |
+----------+-----------+
           |
           |  Async Save
           v
+----------------------+
|     DataStorage      |
|  (SQLite + JSONL)    |
|  - Dedup by key+hash |
|  - Last_updated per  |
|    project           |
+----------------------+
```
---
## Legend / Design Notes

- **Concurrency Layer:**  
  - `Semaphore` controls max concurrent HTTP requests  
  - `TokenBucket` enforces rate limit with burst support  

- **SSL Handling:**  
  - Uses `certifi` CA bundle for cross-platform SSL verification  

- **Incremental Fetching:**  
  - Only issues updated since `last_updated` are fetched  

- **Parallel Issue Fetching:**  
  - Issues in each page are fetched concurrently using `asyncio.as_completed`  

- **Data Storage:**  
  - Deduplication and checkpointing ensure resumable runs  
  - Output JSONL is structured for LLM training  

- **Derived Tasks:**  
  - Summary, classification hints, and QnA are generated per issue for LLM datasets  


