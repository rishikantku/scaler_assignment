import re
import html
import hashlib
from datetime import datetime, timezone
from typing import List, Optional

def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()

def strip_html(text: Optional[str]) -> str:
    if not text:
        return ""
    text = re.sub(r"(?i)<(br|br/|br\s*/)>", "\n", text)
    text = re.sub(r"</p\s*>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<script[\s\S]*?</script>", "", text, flags=re.IGNORECASE)
    text = re.sub(r"<style[\s\S]*?</style>", "", text, flags=re.IGNORECASE)
    text = re.sub(r"<.*?>", "", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()

def summarize(text: str, n_sentences: int = 2) -> str:
    if not text:
        return ""
    sentences = re.split(r"(?<=[.!?])\s+", text)
    return " ".join(sentences[:n_sentences]).strip()

def classify_from_labels(labels: List[str]) -> str:
    if not labels:
        return "unknown"
    ls = [l.lower() for l in labels]
    if any("bug" in l for l in ls):
        return "bug"
    if any("enhancement" in l or "feature" in l for l in ls):
        return "feature"
    if any("perf" in l for l in ls):
        return "performance"
    return labels[0]

def content_hash(title: str, description: str) -> str:
    m = hashlib.sha256()
    m.update((title or "").encode("utf-8"))
    m.update(b"\n---\n")
    m.update((description or "").encode("utf-8"))
    return m.hexdigest()

def safe_get(d: dict, *keys):
    for k in keys:
        if not isinstance(d, dict):
            return None
        d = d.get(k)
    return d
