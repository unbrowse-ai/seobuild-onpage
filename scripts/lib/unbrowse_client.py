"""Unbrowse client for seobuild-onpage (replaces DataForSEO and Massive).

Uses the vendored official zero-dependency Unbrowse Python SDK (`lib/unbrowse`)
against a local Unbrowse node (`UNBROWSE_NODE` / `UNBROWSE_URL`, default
`http://127.0.0.1:7788`).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path
from typing import Any, Optional

_LIB_DIR = str(Path(__file__).resolve().parent)
if _LIB_DIR not in sys.path:
    sys.path.insert(0, _LIB_DIR)

from unbrowse import Unbrowse, UnbrowseError  # noqa: E402

DEFAULT_NODE_URL = "http://127.0.0.1:7788"
GOOGLE_ORGANIC_GOAL = (
    "Google organic search results for a keyword "
    "(titles, urls, snippets, people also ask)"
)
GOOGLE_AUTOCOMPLETE_GOAL = "Google search autocomplete suggestions for a keyword"
PAGE_CONTENT_GOAL = "Read page title, text content, headings, and links"

# Numeric location code compatibility map -> ISO-3166 alpha-2 country code (`gl`)
LOCATION_CODE_TO_GL = {
    2840: "us",
    2826: "gb",
    2124: "ca",
    2036: "au",
    2702: "sg",
    2276: "de",
    2250: "fr",
    2356: "in",
    2392: "jp",
    2076: "br",
    2724: "es",
    2380: "it",
    2528: "nl",
}

_PREFERRED_KEYS = (
    "organic_results",
    "organic",
    "organicResults",
    "search_results",
    "results",
    "items",
    "links",
)
_SKIP_KEYS = {
    "people_also_ask",
    "peopleAlsoAsk",
    "related_questions",
    "relatedQuestions",
    "paa",
    "ads",
    "ad_results",
    "paid_results",
    "knowledge_graph",
    "state",
}
_NOISE_TEXT = re.compile(
    r"^(read more|privacy policy|terms|about|settings|help|feedback|sign in|"
    r"more results from |next|previous|images|videos|news|shopping|maps|books|flights|finance)$",
    re.IGNORECASE,
)
_CRUMB_RE = re.compile(r"(https?://[^\s›]+(?:\s*›\s*[^\s›]+)*)", re.IGNORECASE)
_REDDIT_CARD_RE = re.compile(r"^(.*?)\s+Reddit\s*·\s*(r/[A-Za-z0-9_]+)", re.IGNORECASE)

_DOM_EXTRACT_JS = (
    'JSON.stringify((() => {'
    'const maxDepth = (el, d) => {'
    '  if (!el || d > 12) return d;'
    '  const ch = el.children;'
    '  let m = d;'
    '  for (let i = 0; i < Math.min(ch.length, 40); i++) {'
    '    const cd = maxDepth(ch[i], d + 1);'
    '    if (cd > m) m = cd;'
    '  }'
    '  return m;'
    '};'
    'const main = document.querySelector("main, article") || document.body;'
    'return {'
    '  title: document.title || "",'
    '  description: (document.querySelector("meta[name=\\"description\\"]") || {}).content || "",'
    '  headings: Array.from(document.querySelectorAll("h1,h2,h3,h4,h5,h6")).slice(0,120)'
    '    .map(h => h.tagName + ": " + (h.innerText || "").replace(/\\s+/g, " ").trim())'
    '    .filter(s => !s.endsWith(": ")),'
    '  links: Array.from(document.querySelectorAll("a[href]")).slice(0,250)'
    '    .map(a => ({anchor: (a.innerText || "").replace(/\\s+/g, " ").trim(), url: a.href}))'
    '    .filter(l => l.anchor && l.url && /^https?:/i.test(l.url)),'
    '  text: (document.body ? document.body.innerText : "").slice(0,60000),'
    '  max_dom_depth: main ? maxDepth(main, 0) : 0'
    '};'
    '})())'
)


def is_google_redirect(url: str) -> bool:
    try:
        p = urllib.parse.urlparse(url or "")
    except ValueError:
        return False
    host = (p.hostname or "").lower()
    return (host == "google.com" or host.endswith(".google.com")) and p.path in ("/goto", "/url")


def domain_from_breadcrumb(breadcrumb: str) -> str:
    m = re.match(r"\s*(https?://[^\s›]+)", breadcrumb or "")
    if not m:
        return ""
    return (urllib.parse.urlparse(m.group(1)).hostname or "").lower()


def _is_google_host(hostname: str) -> bool:
    h = (hostname or "").lower()
    return h == "google.com" or h.endswith(".google.com")


def _clean_url(raw: str) -> str:
    try:
        u = urllib.parse.urlparse(raw)
        if _is_google_host(u.hostname or "") and u.path == "/url":
            qs = urllib.parse.parse_qs(u.query)
            target = (qs.get("q") or qs.get("url") or [""])[0]
            if target.startswith(("http://", "https://")):
                return target
    except Exception:
        pass
    return raw


def _collapse_doubled(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", text).strip()
    words = cleaned.split(" ")
    if len(words) >= 2 and len(words) % 2 == 0:
        half = len(words) // 2
        if " ".join(words[:half]).lower() == " ".join(words[half:]).lower():
            return " ".join(words[:half])
    return cleaned


def _parse_dom_link(text: str) -> Optional[tuple[str, str]]:
    trimmed = re.sub(r"\s+", " ", text).strip()
    if not trimmed or _NOISE_TEXT.match(trimmed):
        return None
    m = _CRUMB_RE.search(trimmed)
    if m:
        before = trimmed[:m.start()].strip()
        parts = [p.strip() for p in re.split(r"\s*›\s*", m.group(1)) if p.strip()]
        base_part = re.sub(r"(\.\.\.|…)$", "", parts[0])
        u = urllib.parse.urlparse(base_part)
        if u.scheme in ("http", "https") and u.netloc and not _is_google_host(u.hostname or ""):
            segs = [s for s in parts[1:] if s and "..." not in s and "…" not in s]
            prefix = u.path.rstrip("/")
            path = (
                prefix + "/" + "/".join(urllib.parse.quote(s, safe="-._~()") for s in segs)
                if segs
                else (u.path or "/")
            )
            return _collapse_doubled(before or u.netloc), f"{u.scheme}://{u.netloc}{path}"
        return None
    rm = _REDDIT_CARD_RE.match(trimmed)
    if rm:
        return _collapse_doubled(rm.group(1) or rm.group(2)), f"https://www.reddit.com/{rm.group(2)}"
    return None


def _location_to_gl(location: Any) -> str:
    if isinstance(location, int) or (isinstance(location, str) and location.isdigit()):
        return LOCATION_CODE_TO_GL.get(int(location), "us")
    s = str(location or "us").strip().lower()
    if len(s) == 2 and s.isalpha():
        return s
    return "us"


def _resolve_token(explicit: str = "") -> str:
    tok = (explicit or os.environ.get("UNBROWSE_AGENT_TOKEN") or "").strip()
    if tok:
        return tok
    for binary in ("unbrowse-node", "unbrowse"):
        exe = shutil.which(binary)
        if not exe:
            continue
        try:
            p = subprocess.run([exe, "agent", "token"], text=True, capture_output=True, timeout=5)
            if p.returncode == 0 and p.stdout.strip():
                return p.stdout.strip().splitlines()[-1].strip()
        except Exception:
            pass
    return ""


def _unwrap_eval_json(raw: Any) -> dict[str, Any]:
    val = raw
    for _ in range(3):
        if isinstance(val, dict):
            return val
        if isinstance(val, str):
            s = val.strip()
            if not s:
                return {}
            try:
                val = json.loads(s)
                continue
            except Exception:
                return {"text": s}
        break
    return {}


def extract_organic_rows(data: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []

    def from_list(lst: list[Any]) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for item in lst:
            if not isinstance(item, dict):
                continue
            raw_title = item.get("title", "").strip() if isinstance(item.get("title"), str) else ""
            raw_text = item.get("text", "").strip() if isinstance(item.get("text"), str) else ""
            raw_url = next((item[k] for k in ("url", "link", "href", "uri") if isinstance(item.get(k), str)), "")
            url = _clean_url(raw_url) if raw_url else ""
            title = raw_title
            desc = next((item[k] for k in ("description", "snippet", "summary") if isinstance(item.get(k), str)), "")
            if url:
                u = urllib.parse.urlparse(url)
                if _is_google_host(u.hostname or "") and u.path not in ("/goto", "/url"):
                    continue
            if url and is_google_redirect(url):
                parsed = _parse_dom_link(raw_text or raw_title)
                if not parsed:
                    continue
                title = raw_title or parsed[0]
                url = parsed[1]
            elif not title and raw_text:
                if _NOISE_TEXT.match(raw_text):
                    continue
                parsed = _parse_dom_link(raw_text)
                title = parsed[0] if parsed else _collapse_doubled(raw_text)
            if not title or not url.startswith(("http://", "https://")):
                continue
            host = (urllib.parse.urlparse(url).hostname or "").lower()
            if host.startswith("www."):
                host = host[4:]
            rows.append({
                "position": len(rows) + 1,
                "url": url,
                "domain": host,
                "title": title,
                "description": desc,
                "highlighted": item.get("highlighted") if isinstance(item.get("highlighted"), list) else [],
            })
        return rows

    def walk(node: Any, key: str, depth: int) -> None:
        if depth > 8 or node is None or key in _SKIP_KEYS:
            return
        if isinstance(node, list):
            rows = from_list(node)
            if rows:
                out.extend(rows)
            else:
                for ch in node:
                    walk(ch, key, depth + 1)
            return
        if not isinstance(node, dict):
            return
        for pref in _PREFERRED_KEYS:
            if pref in node:
                before = len(out)
                walk(node[pref], pref, depth + 1)
                if len(out) > before:
                    return
        for k, v in node.items():
            if k not in _PREFERRED_KEYS:
                before = len(out)
                walk(v, k, depth + 1)
                if len(out) > before:
                    return

    walk(data, "", 0)
    seen: set[str] = set()
    unique: list[dict[str, Any]] = []
    for row in out:
        norm = row["url"].rstrip("/").lower()
        if norm in seen:
            continue
        seen.add(norm)
        row["position"] = len(unique) + 1
        unique.append(row)
    return unique


class UnbrowseSEOClient:
    """Drop-in Unbrowse-backed research client for seobuild-onpage."""

    def __init__(self, node_url: str = "", agent_token: str = "", timeout: float = 180.0):
        raw = (
            node_url
            or os.environ.get("UNBROWSE_NODE")
            or os.environ.get("UNBROWSE_URL")
            or DEFAULT_NODE_URL
        ).strip()
        p = urllib.parse.urlparse(raw)
        if p.scheme not in ("http", "https") or not p.netloc:
            raise ValueError(f"Invalid Unbrowse node URL: {raw!r}")
        self.base_url = f"{p.scheme}://{p.netloc}"
        self.token = _resolve_token(agent_token)
        self.timeout = timeout
        self._client = Unbrowse(token=self.token or None, base_url=self.base_url, timeout=timeout)

    def whoami(self) -> dict[str, Any]:
        w = self._client.whoami()
        return {"agent": w.agent, "node": w.node, "browser": w.browser}

    def serp_live(
        self,
        keyword: str,
        location: Any = 2840,
        language: str = "en",
        depth: int = 10,
    ) -> dict[str, Any]:
        gl = _location_to_gl(location)
        hl = (language or "en").strip().lower()
        pages = max(1, min((depth + 9) // 10, 5))
        organic: list[dict[str, Any]] = []
        seen: set[str] = set()
        paa: list[str] = []
        ai_overview: Optional[str] = None

        for page_idx in range(pages):
            params = {"q": keyword, "hl": hl, "gl": gl, "num": "10"}
            if page_idx > 0:
                params["start"] = str(page_idx * 10)
            url = "https://www.google.com/search?" + urllib.parse.urlencode(params)
            res = None
            for attempt in range(3):
                try:
                    res = self._client.do(GOOGLE_ORGANIC_GOAL, url=url, fields=["*"], wait_ms=180000)
                    break
                except UnbrowseError as exc:
                    if exc.code == "unavailable" and attempt < 2:
                        time.sleep(2.0 * (attempt + 1))
                        continue
                    raise RuntimeError(f"Unbrowse SERP error ({exc.code}): {exc}") from exc
            if res.how == "browse":
                raise RuntimeError(f"Google SERP requires manual interaction ({res.why or 'browse'})")
            if not res.result or not res.result.ok:
                raise RuntimeError(f"Unbrowse SERP failed: {res.result.error if res.result else 'empty'}")
            data = res.result.data
            if page_idx == 0 and isinstance(data, dict) and isinstance(data.get("text"), str):
                txt = data["text"]
                if "AI Overview" in txt:
                    ai_overview = re.sub(r"\s+", " ", txt.split("AI Overview", 1)[1].strip())[:1200]
                if "People also ask" in txt:
                    for line in txt.split("People also ask", 1)[1][:2000].splitlines():
                        s = line.strip()
                        if s.endswith("?") and 10 <= len(s) <= 180 and s not in paa:
                            paa.append(s)
            rows = extract_organic_rows(data)
            for row in rows:
                norm = row["url"].rstrip("/").lower()
                if norm in seen:
                    continue
                seen.add(norm)
                row["position"] = len(organic) + 1
                organic.append(row)
            if len(rows) < 5 or len(organic) >= depth:
                break

        return {
            "organic": organic[:depth],
            "paa": paa,
            "featured_snippet": None,
            "ai_overview": ai_overview,
            "total_results": None,
            "source": "unbrowse",
        }

    def related_keywords(
        self,
        keyword: str,
        location: Any = 2840,
        language: str = "en",
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        gl = _location_to_gl(location)
        hl = (language or "en").strip().lower()
        url = "https://www.google.com/complete/search?" + urllib.parse.urlencode({
            "client": "firefox",
            "hl": hl,
            "gl": gl,
            "q": keyword,
        })
        try:
            res = self._client.do(GOOGLE_AUTOCOMPLETE_GOAL, url=url, fields=["*"], wait_ms=60000)
        except UnbrowseError:
            return []
        if res.how == "browse" or not res.result or not res.result.ok:
            return []
        data = res.result.data
        raw_list: list[str] = []
        if isinstance(data, list) and len(data) >= 2 and isinstance(data[1], list):
            raw_list = [str(s).strip() for s in data[1] if isinstance(s, str) and s.strip()]
        elif isinstance(data, dict) and isinstance(data.get("text"), str):
            try:
                parsed = json.loads(data["text"].strip())
                if isinstance(parsed, list) and len(parsed) >= 2 and isinstance(parsed[1], list):
                    raw_list = [str(s).strip() for s in parsed[1] if isinstance(s, str) and s.strip()]
            except Exception:
                pass
        return [
            {"keyword": s, "source": "google_autocomplete"}
            for s in list(dict.fromkeys(raw_list))[:limit]
        ]

    def content_parse(self, url: str, country: Optional[str] = None) -> Optional[dict[str, Any]]:
        if not url or not url.startswith(("http://", "https://")):
            return None
        host = urllib.parse.urlparse(url).hostname or ""
        data: Any = None
        try:
            res = self._client.do(PAGE_CONTENT_GOAL, url=url, fields=["*"], browser="never")
            if res.how in ("called", "network", "learned") and res.result and res.result.ok and res.result.data:
                data = res.result.data
        except UnbrowseError:
            pass

        if data is None:
            try:
                open_reply = self._client.browse(["open", url], site=host, goal=PAGE_CONTENT_GOAL, timeout=45)
                if getattr(open_reply, "needs_owner", False):
                    return None
                eval_reply = self._client.browse(["eval", _DOM_EXTRACT_JS], site=host, timeout=25)
                data = _unwrap_eval_json(getattr(eval_reply, "output", ""))
            except UnbrowseError:
                return None

        if not isinstance(data, dict):
            return None
        title = str(data.get("title") or "").strip()
        if any(tok in title.lower() for tok in ("just a moment...", "attention required", "verify you are human")):
            return None
        text = str(data.get("text") or "").strip()
        words = [w for w in re.split(r"\s+", text) if w]
        headings = [str(h) for h in (data.get("headings") or []) if h]
        links = [
            {
                "text": str(lk.get("anchor") or lk.get("text") or "").strip(),
                "anchor": str(lk.get("anchor") or lk.get("text") or "").strip(),
                "url": str(lk.get("url") or "").strip(),
            }
            for lk in (data.get("links") or [])
            if isinstance(lk, dict) and lk.get("url")
        ]
        return {
            "title": title,
            "word_count": len(words),
            "headings": headings,
            "plain_text_size": len(text.encode("utf-8")),
            "text": text,
            "links": links,
            "max_dom_depth": int(data.get("max_dom_depth") or 0),
            "source": "unbrowse",
        }
