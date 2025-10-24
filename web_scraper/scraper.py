import asyncio
import aiohttp
import ssl
import certifi
import logging
import random
from datetime import datetime
from .config import JIRA_BASE, MAX_RETRIES, USER_AGENT, PAGE_SIZE
from .utils import strip_html, summarize, classify_from_labels, content_hash, safe_get
from .rate_limiter import TokenBucket
from .db import DataStorage

class JiraScraper:
    def __init__(self, projects, storage: DataStorage, token_bucket: TokenBucket,
                 max_concurrent=50, conn_limit=100):
        self.projects = projects
        self.storage = storage
        self.token_bucket = token_bucket
        self.semaphore = asyncio.Semaphore(max_concurrent)
        self.connector = aiohttp.TCPConnector(limit=conn_limit)
        self.session: aiohttp.ClientSession = None
        self.stop_requested = False
        self.stats = {"pages":0, "fetched":0, "skipped":0, "failures":0}

    async def __aenter__(self):
        ssl_ctx = ssl.create_default_context(cafile=certifi.where())
        self.session = aiohttp.ClientSession(
            connector=aiohttp.TCPConnector(ssl=ssl_ctx, limit=self.connector.limit),
            timeout=aiohttp.ClientTimeout(total=30),
            headers={"User-Agent": USER_AGENT}
        )
        await self.storage.init_db()
        return self

    async def __aexit__(self, exc_type, exc, tb):
        if self.session:
            await self.session.close()

    async def _get_json(self, url: str):
        attempt = 0
        while attempt < MAX_RETRIES and not self.stop_requested:
            attempt += 1
            await self.token_bucket.consume(1)
            await self.semaphore.acquire()
            try:
                async with self.session.get(url) as resp:
                    if resp.status == 200:
                        return await resp.json()
                    if resp.status == 429:
                        delay = int(resp.headers.get("Retry-After", 2 ** attempt + random.random()))
                        logging.warning(f"429 → sleeping {delay:.1f}s")
                        await asyncio.sleep(delay)
                        continue
                    if 500 <= resp.status < 600:
                        delay = 2 ** attempt + random.random()
                        logging.warning(f"{resp.status} → retry {attempt}/{MAX_RETRIES} after {delay:.1f}s")
                        await asyncio.sleep(delay)
                        continue
                    logging.warning(f"HTTP {resp.status} for {url}")
                    return None
            except aiohttp.ClientSSLError as e:
                logging.warning(f"SSL error on attempt {attempt}: {e}")
            except aiohttp.ClientError as e:
                logging.warning(f"Client error on attempt {attempt}: {e}")
            finally:
                try:
                    self.semaphore.release()
                except Exception:
                    pass
        return None

    def _format_jira_datetime(self, dt_str: str) -> str:
        if not dt_str:
            return "2000-01-01 00:00"
        dt = datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d %H:%M")

    async def fetch_issue_detail(self, key: str):
        url = f"{JIRA_BASE}/rest/api/2/issue/{key}?expand=renderedFields"
        data = await self._get_json(url)
        if not data:
            self.stats["failures"] += 1
            return None

        fields = data.get("fields", {}) or {}
        project_key = safe_get(fields, "project", "key") or ""
        title = fields.get("summary") or ""
        desc_text = strip_html(fields.get("description") or "")
        comments = [{"author": safe_get(c,"author","displayName") or safe_get(c,"author","name"),
                     "created": c.get("created"),
                     "body": strip_html(c.get("body",""))}
                    for c in safe_get(fields,"comment","comments") or []]

        obj = {
            "id": f"{project_key}-{data.get('key')}",
            "metadata": {
                "key": data.get("key"),
                "project": project_key,
                "title": title,
                "issueType": safe_get(fields,"issuetype","name") or "",
                "status": safe_get(fields,"status","name") or "",
                "priority": safe_get(fields,"priority","name") or "",
                "reporter": safe_get(fields,"reporter","displayName") or safe_get(fields,"reporter","name"),
                "assignee": safe_get(fields,"assignee","displayName") or safe_get(fields,"assignee","name"),
                "labels": fields.get("labels") or [],
                "created": fields.get("created"),
                "updated": fields.get("updated")
            },
            "description": desc_text,
            "comments": comments,
            "derived": {
                "summary": summarize(desc_text, 2),
                "classification_hint": classify_from_labels(fields.get("labels") or []),
                "qna": {
                    "question": f'What is the issue described by "{title}"?',
                    "answer": summarize(desc_text,2) or "No description"
                }
            },
            "source": "jira.apache.org",
            "scraped_at": datetime.utcnow().isoformat()
        }
        return obj

    async def scrape_project(self, project: str):
        last_updated = await self.storage.get_last_updated(project)
        last_updated_fmt = self._format_jira_datetime(last_updated)
        start_at = 0
        logging.info(f"=== Project {project} starting from {last_updated_fmt} ===")

        while not self.stop_requested:
            jql = f'project={project} AND updated >= "{last_updated_fmt}" ORDER BY created ASC'
            search_url = f"{JIRA_BASE}/rest/api/2/search?jql={aiohttp.helpers.quote(jql)}&startAt={start_at}&maxResults={PAGE_SIZE}&fields=summary,description,created,updated,reporter,assignee,status,labels,priority,issuetype,comment"

            logging.info(f"[{project}] Fetching page at startAt={start_at}")
            page = await self._get_json(search_url)
            if page is None:
                logging.error(f"[{project}] Failed fetching page.")
                return

            issues = page.get("issues") or []
            if not issues:
                logging.info(f"[{project}] No new issues. Project complete.")
                break

            max_updated_in_page = last_updated
            # Fetch all issues in parallel
            tasks = [self.fetch_issue_detail(it["key"]) for it in issues if it.get("key")]
            for coro in asyncio.as_completed(tasks):
                result = await coro
                if not result:
                    continue

                chash = content_hash(result["metadata"].get("title",""), result.get("description",""))
                exists = await self.storage.issue_exists(result["metadata"]["key"], chash)
                if exists:
                    self.stats["skipped"] += 1
                    logging.info(f"[{project}] Skipped duplicate issue {result['metadata']['key']}")
                    continue

                await self.storage.save_issue(result["metadata"]["key"], chash, result)
                self.stats["fetched"] += 1
                logging.info(f"[{project}] Saved issue {result['metadata']['key']}")

                issue_updated = result["metadata"].get("updated")
                if issue_updated and issue_updated > max_updated_in_page:
                    max_updated_in_page = issue_updated

            start_at += PAGE_SIZE
            if start_at >= page.get("total",0):
                break

        await self.storage.set_last_updated(project, max_updated_in_page)
        logging.info(f"[{project}] Updated last_updated checkpoint: {max_updated_in_page}")

    async def run(self):
        logging.info("=== Starting Jira Scraper Run ===")
        async with self:
            for project in self.projects:
                if self.stop_requested:
                    break
                await self.scrape_project(project)
        logging.info("=== Scraper run finished ===")
        logging.info(f"Stats: {self.stats}")
