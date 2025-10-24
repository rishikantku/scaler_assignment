import asyncio
import logging
from web_scraper.scraper import JiraScraper
from web_scraper.db import DataStorage
from web_scraper.rate_limiter import TokenBucket
from web_scraper.config import PROJECTS, JSONL_FILE, SQLITE_DB, MAX_CONCURRENT_REQUESTS, CONNECTION_LIMIT, REQUESTS_PER_SECOND, BURST

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

async def main():
    storage = DataStorage(SQLITE_DB, JSONL_FILE)
    bucket = TokenBucket(REQUESTS_PER_SECOND, BURST)
    scraper = JiraScraper(PROJECTS, storage, bucket, MAX_CONCURRENT_REQUESTS, CONNECTION_LIMIT)
    try:
        await scraper.run()
    except KeyboardInterrupt:
        logging.warning("Interrupted. Stopping scraper...")
        scraper.stop_requested = True

if __name__ == "__main__":
    asyncio.run(main())
