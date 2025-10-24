from pathlib import Path

PROJECTS = ["HADOOP"]
PAGE_SIZE = 50
MAX_CONCURRENT_REQUESTS = 50
CONNECTION_LIMIT = 100
REQUESTS_PER_SECOND = 8
BURST = 16
MAX_RETRIES = 6
REQUEST_TIMEOUT = 30
DATA_DIR = Path(__file__).parent.parent / "data"
DATA_DIR.mkdir(exist_ok=True)
JSONL_FILE = DATA_DIR / "hadoop_jira.jsonl"
SQLITE_DB = DATA_DIR / "scraper_state.db"
USER_AGENT = "Apache-Jira-LLM-Scraper-Async/1.0"
JIRA_BASE = "https://issues.apache.org/jira"
