"""
매일 AI 소식을 모아 "AI를 일에 쓰는 사람"을 위한 브리핑 글을 생성하는 스크립트.

동작 순서:
1. 수집: Hacker News + 공식 블로그/IT 매체/Product Hunt/GeekNews RSS에서 최근 후보를 모은다.
2. 선별: Claude가 후보 목록을 보고 오늘 다룰 5~7개를 고른다 (AI와 무관하거나 중복인 것은 제외).
3. 보강: 고른 항목만 원문 본문과 HN 상위 댓글을 실제로 가져온다.
4. 작성: Claude가 '누구나 읽는 요약 + 개발자 메모' 2층 구조로 쓴다. 근거는 3번에서 가져온 자료뿐.
5. 저장: 마크다운은 src/content/blog/, 구조화 데이터(JSON)는 data/posts/에 저장.
   링크는 Claude가 쓰지 않고 수집 데이터에서 직접 붙인다 (링크 환각 방지).

필요한 환경변수:
- ANTHROPIC_API_KEY : Anthropic API 키 (GitHub repo secret으로 설정)
- DRY_RUN=1         : (선택) 수집 결과만 출력하고 API는 호출하지 않음
로컬에서는 프로젝트 루트의 .env 파일에 ANTHROPIC_API_KEY=... 를 넣어두면 자동으로 읽는다.
"""

import datetime
import email.utils
import glob
import gzip
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

KST = datetime.timezone(datetime.timedelta(hours=9))
NOW = datetime.datetime.now(datetime.timezone.utc)
USER_AGENT = "Mozilla/5.0 (compatible; daily-ai-briefing/1.0)"
MODEL = "claude-opus-5-5"

BLOG_DIR = "src/content/blog"
DATA_DIR = "data/posts"

# ---------------------------------------------------------------------------
# 수집 소스 설정 (자유롭게 추가/수정 가능)
# ---------------------------------------------------------------------------

HN_KEYWORDS = [
    "AI", "LLM", "ChatGPT", "OpenAI", "Claude", "Anthropic",
    "Gemini", "AI agent", "Copilot", "open source model",
]
HN_MIN_POINTS = 30

# ai_only=True 인 피드는 AI 키워드가 들어간 항목만 남긴다.
# hours: 이 시간 이내에 올라온 글만 수집 (공식 블로그는 글이 드물어서 넉넉하게)
RSS_FEEDS = [
    {"name": "OpenAI", "url": "https://openai.com/news/rss.xml", "ai_only": False, "hours": 72, "limit": 5},
    {"name": "Google AI", "url": "https://blog.google/technology/ai/rss/", "ai_only": False, "hours": 72, "limit": 5},
    {"name": "Google DeepMind", "url": "https://deepmind.google/blog/rss.xml", "ai_only": False, "hours": 72, "limit": 5},
    {"name": "Hugging Face", "url": "https://huggingface.co/blog/feed.xml", "ai_only": False, "hours": 72, "limit": 5},
    {"name": "The Verge", "url": "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml", "ai_only": False, "hours": 36, "limit": 8},
    {"name": "TechCrunch", "url": "https://techcrunch.com/category/artificial-intelligence/feed/", "ai_only": False, "hours": 36, "limit": 8},
    {"name": "Product Hunt", "url": "https://www.producthunt.com/feed", "ai_only": True, "hours": 36, "limit": 8},
    {"name": "GeekNews", "url": "https://news.hada.io/rss/news", "ai_only": True, "hours": 36, "limit": 8},
]

AI_PATTERN = re.compile(
    r"\bAI\b|\bLLM|GPT|Claude|Gemini|OpenAI|Anthropic|agent|에이전트|인공지능|머신러닝|딥러닝|생성형|챗봇|모델",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# 공통 유틸
# ---------------------------------------------------------------------------

def http_get(url, timeout=15, max_bytes=2_000_000):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        ctype = resp.headers.get("content-type", "")
        body = resp.read(max_bytes)
    # 요청하지 않아도 gzip으로 보내는 서버가 있다 (예: DeepMind 피드)
    if body[:2] == b"\x1f\x8b":
        body = gzip.decompress(body)
    return body, ctype


class _TextExtractor(HTMLParser):
    """HTML에서 본문으로 보이는 텍스트(p, h1~h3, li)만 뽑는다."""

    KEEP = {"p", "h1", "h2", "h3", "li"}
    SKIP = {"script", "style", "nav", "footer", "header", "aside", "form"}

    def __init__(self):
        super().__init__()
        self.parts = []
        self._keep_depth = 0
        self._skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip_depth += 1
        elif tag in self.KEEP:
            self._keep_depth += 1
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip_depth:
            self._skip_depth -= 1
        elif tag in self.KEEP and self._keep_depth:
            self._keep_depth -= 1

    def handle_data(self, data):
        if self._keep_depth and not self._skip_depth:
            self.parts.append(data)


def html_to_text(raw_html, limit):
    parser = _TextExtractor()
    try:
        parser.feed(raw_html)
    except Exception:
        return ""
    text = re.sub(r"[ \t]+", " ", "".join(parser.parts))
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    return text[:limit]


def strip_tags(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def strip_tracking(url):
    """utm_* 같은 추적 파라미터 제거 (독자에게 보여줄 링크용)"""
    p = urllib.parse.urlsplit(url)
    query = "&".join(
        q for q in p.query.split("&") if q and not q.startswith(("utm_", "ref=", "source="))
    )
    return urllib.parse.urlunsplit((p.scheme, p.netloc, p.path, query, p.fragment))


def normalize_url(url):
    p = urllib.parse.urlsplit(url)
    query = "&".join(
        q for q in p.query.split("&") if q and not q.startswith(("utm_", "ref=", "source="))
    )
    return urllib.parse.urlunsplit((p.scheme, p.netloc.lower(), p.path.rstrip("/"), query, ""))


def parse_date(s):
    if not s:
        return None
    s = s.strip()
    try:
        return email.utils.parsedate_to_datetime(s)
    except (TypeError, ValueError):
        pass
    try:
        return datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# 1. 수집
# ---------------------------------------------------------------------------

def fetch_hn(hours=30):
    since_ts = int((NOW - datetime.timedelta(hours=hours)).timestamp())
    out = []
    for kw in HN_KEYWORDS:
        params = {
            "query": kw,
            "tags": "story",
            "numericFilters": f"created_at_i>{since_ts},points>={HN_MIN_POINTS}",
            "hitsPerPage": "15",
        }
        url = f"https://hn.algolia.com/api/v1/search_by_date?{urllib.parse.urlencode(params)}"
        try:
            raw, _ = http_get(url)
            data = json.loads(raw.decode("utf-8"))
        except Exception as e:
            print(f"WARN: HN '{kw}' 검색 실패: {e}", file=sys.stderr)
            continue
        for hit in data.get("hits", []):
            oid = hit.get("objectID")
            hn_link = f"https://news.ycombinator.com/item?id={oid}"
            out.append({
                "source": "Hacker News",
                "title": hit.get("title") or "",
                "url": hit.get("url") or hn_link,
                "summary": strip_tags(hit.get("story_text"))[:300],
                "points": hit.get("points", 0),
                "num_comments": hit.get("num_comments", 0),
                "hn_id": oid,
                "hn_link": hn_link,
            })
    return out


def _find_text(el, names):
    for n in names:
        found = el.find(n)
        if found is not None and (found.text or "").strip():
            return found.text.strip()
    return ""


def fetch_rss(feed):
    try:
        raw, _ = http_get(feed["url"], max_bytes=5_000_000)
        root = ET.fromstring(raw)
    except Exception as e:
        print(f"WARN: {feed['name']} 피드 실패: {e}", file=sys.stderr)
        return []

    atom = "{http://www.w3.org/2005/Atom}"
    entries = root.findall(".//item") or root.findall(f".//{atom}entry")
    since = NOW - datetime.timedelta(hours=feed["hours"])
    out = []
    for e in entries:
        title = strip_tags(_find_text(e, ["title", f"{atom}title"]))
        link = _find_text(e, ["link"])
        if not link:
            for l in e.findall(f"{atom}link"):
                if l.get("rel", "alternate") == "alternate" and l.get("href"):
                    link = l.get("href")
                    break
        date = parse_date(_find_text(e, ["pubDate", f"{atom}published", f"{atom}updated"]))
        summary = strip_tags(_find_text(e, ["description", f"{atom}summary", f"{atom}content"]))[:300]

        if not title or not link:
            continue
        if date is None or date.tzinfo is None or date < since:
            continue
        if feed["ai_only"] and not AI_PATTERN.search(f"{title} {summary}"):
            continue
        out.append({"source": feed["name"], "title": title, "url": strip_tracking(link), "summary": summary})
        if len(out) >= feed["limit"]:
            break
    return out


def recently_covered_urls(days=7):
    """최근 N일 글에서 이미 다룬 URL (중복 소개 방지)"""
    files = sorted(glob.glob(f"{BLOG_DIR}/*-ai-tools.md"))[-days:]
    urls = set()
    for f in files:
        with open(f, encoding="utf-8") as fh:
            for u in re.findall(r"https?://[^\s)\]>\"']+", fh.read()):
                urls.add(normalize_url(u))
    return urls


def collect_candidates():
    raw = fetch_hn()
    for feed in RSS_FEEDS:
        raw += fetch_rss(feed)

    seen = recently_covered_urls()
    by_url = {}
    for c in raw:
        key = normalize_url(c["url"])
        if key in seen or (c.get("hn_link") and normalize_url(c["hn_link"]) in seen):
            continue
        # 같은 URL이 여러 HN 키워드에 걸리면 한 번만
        if key not in by_url or c.get("points", 0) > by_url[key].get("points", 0):
            by_url[key] = c

    candidates = list(by_url.values())
    candidates.sort(key=lambda c: c.get("points", 0), reverse=True)
    for i, c in enumerate(candidates, 1):
        c["id"] = f"c{i}"
    return candidates


# ---------------------------------------------------------------------------
# 2. 선별 (Claude)
# ---------------------------------------------------------------------------

AUDIENCE = (
    "독자는 'AI를 일에 쓰는 한국 사람들'이다. 기획자, 마케터, 디자이너, 학생, 직장인, 개발자가 섞여 있다. "
    "모두가 읽는 쉬운 요약을 기본으로 하고, 개발자에게만 필요한 내용은 따로 분리한다."
)


class Pick(BaseModel):
    id: str = Field(description="후보 id (예: c3)")
    reason: str = Field(description="고른 이유 한 문장")
    related_ids: List[str] = Field(
        default_factory=list,
        description="같은 소식을 다룬 다른 후보 id들 (없으면 빈 배열)",
    )


class Selection(BaseModel):
    picks: List[Pick]


def claude_parse(client, system, user, schema, effort):
    from anthropic import transform_schema

    response = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={
            "effort": effort,
            "format": {"type": "json_schema", "schema": transform_schema(schema)},
        },
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    if response.stop_reason == "refusal":
        raise RuntimeError(f"Claude가 요청을 거절했습니다: {response.stop_details}")
    if response.stop_reason == "max_tokens":
        raise RuntimeError("응답이 max_tokens에서 잘렸습니다.")
    text = "".join(b.text for b in response.content if b.type == "text")
    return schema.model_validate_json(text)


def select_items(client, candidates):
    lines = []
    for c in candidates:
        meta = f" [HN {c['points']}점, 댓글 {c['num_comments']}개]" if c.get("hn_id") else ""
        summary = f" — {c['summary']}" if c["summary"] else ""
        lines.append(f"{c['id']} | {c['source']}{meta} | {c['title']}{summary}")

    system = (
        "너는 매일 아침 AI 브리핑을 만드는 편집장이다. " + AUDIENCE + "\n\n"
        "후보 목록에서 오늘 다룰 항목을 5~7개 골라라.\n"
        "고르는 기준 (중요한 순서):\n"
        "1. 독자의 일이나 일상에 실제로 영향을 주는가 (새 서비스·기능 출시, 요금·정책 변화, 써볼 수 있는 도구)\n"
        "2. 업계 흐름을 이해하는 데 꼭 필요한 큰 소식인가 (주요 모델 출시, 대형 투자·인수, 규제)\n"
        "3. 개발자에게 특히 유용한 도구·오픈소스는 1~2개 정도 포함\n"
        "제외: AI와 직접 관련 없는 글, 근거 없는 의견 글이나 단순 잡담.\n"
        "같은 소식을 여러 후보가 다루면 내용이 가장 충실한 후보 하나를 id로 고르고, "
        "나머지(특히 Hacker News 후보)는 related_ids에 넣어라. 함께 묶어서 자료로 쓴다.\n"
        "한 출처에 몰리지 않게 다양하게 고르고, 비개발자도 관심 가질 항목이 절반 이상이 되게 해라."
    )
    user = "오늘의 후보:\n\n" + "\n".join(lines)
    selection = claude_parse(client, system, user, Selection, effort="medium")

    by_id = {c["id"]: c for c in candidates}
    picked, used = [], set()
    for p in selection.picks:
        if p.id not in by_id or p.id in used:
            continue
        item = by_id[p.id]
        item["related"] = [by_id[r] for r in p.related_ids if r in by_id and r != p.id and r not in used]
        used.add(p.id)
        used.update(r["id"] for r in item["related"])
        picked.append(item)
    return picked[:7]


# ---------------------------------------------------------------------------
# 3. 보강: 원문 본문 + HN 상위 댓글
# ---------------------------------------------------------------------------

def fetch_article_text(url, limit=4000):
    if "news.ycombinator.com" in url:
        return ""
    try:
        raw, ctype = http_get(url)
    except Exception as e:
        print(f"WARN: 원문 가져오기 실패 ({url}): {e}", file=sys.stderr)
        return ""
    if "html" not in ctype:
        return ""
    return html_to_text(raw.decode("utf-8", errors="replace"), limit)


def fetch_hn_comments(hn_id, n=6, limit=600):
    """HN이 매긴 순서(상위 댓글 순)대로 최상위 댓글 n개"""
    base = "https://hacker-news.firebaseio.com/v0/item/{}.json"
    try:
        raw, _ = http_get(base.format(hn_id))
        story = json.loads(raw)
    except Exception as e:
        print(f"WARN: HN 댓글 가져오기 실패 ({hn_id}): {e}", file=sys.stderr)
        return []
    comments = []
    for kid in (story or {}).get("kids", [])[: n * 2]:
        try:
            raw, _ = http_get(base.format(kid))
            c = json.loads(raw)
        except Exception:
            continue
        if not c or c.get("deleted") or c.get("dead") or not c.get("text"):
            continue
        comments.append(strip_tags(c["text"])[:limit])
        if len(comments) >= n:
            break
    return comments


def enrich(items):
    for it in items:
        related = it.get("related", [])
        it["article_text"] = fetch_article_text(it["url"])
        # 본문을 못 가져왔으면 같은 소식을 다룬 다른 출처의 원문으로 보충
        for r in related:
            if it["article_text"]:
                break
            it["article_text"] = fetch_article_text(r["url"])

        # HN 토론은 본인 또는 묶인 후보 중 가장 반응이 큰 것에서 가져온다
        hn_sources = [x for x in [it, *related] if x.get("hn_id")]
        if hn_sources:
            hn = max(hn_sources, key=lambda x: x.get("points", 0))
            it.update({k: hn[k] for k in ("hn_id", "hn_link", "points", "num_comments")})
            it["comments"] = fetch_hn_comments(hn["hn_id"])
        else:
            it["comments"] = []

        # 함께 볼 다른 출처 (HN 자체와 같은 URL은 제외)
        it["also"] = [
            {"source": r["source"], "url": r["url"]}
            for r in related
            if r["source"] != "Hacker News" and normalize_url(r["url"]) != normalize_url(it["url"])
        ]
    return items


# ---------------------------------------------------------------------------
# 4. 작성 (Claude)
# ---------------------------------------------------------------------------

Category = Literal["새 서비스·기능", "모델·연구", "업계·정책", "개발자 도구", "생각해볼 거리"]
# 카테고리 페이지 주소. src/consts.ts의 CATEGORIES와 같게 유지할 것
CATEGORY_SLUGS = {
    "새 서비스·기능": "new-features",
    "모델·연구": "models-research",
    "업계·정책": "industry-policy",
    "개발자 도구": "dev-tools",
    "생각해볼 거리": "perspectives",
}


class PostItem(BaseModel):
    id: str = Field(description="다루는 후보 id")
    category: Category
    headline: str = Field(description="한국어 소제목. 무슨 일인지 바로 알 수 있게")
    what: str = Field(description="누구나 이해할 수 있는 2~3문장 요약. 전문용어는 풀어서")
    why_it_matters: str = Field(description="독자의 일에 무엇이 달라지는지 1~2문장")
    try_it: Optional[str] = Field(
        default=None,
        description="지금 써보는 방법 (어디서, 무료/유료, 첫 단계). 자료에 근거가 없으면 null",
    )
    community: Optional[str] = Field(
        default=None,
        description="제공된 HN 댓글을 근거로 한 커뮤니티 반응 1~2문장. 댓글이 없으면 반드시 null",
    )
    dev_notes: Optional[str] = Field(
        default=None,
        description="개발자용 메모: API, 오픈소스 여부, 기술 포인트, 써볼 만한지. 해당 없으면 null",
    )


class Post(BaseModel):
    title: str = Field(description="글 제목. 오늘의 핵심을 담되 낚시성 금지")
    description: str = Field(description="미리보기용 한 문장 요약, 50자 내외")
    intro: str = Field(description="오늘의 흐름 2~3문장")
    items: List[PostItem]
    takeaway: str = Field(description="마무리: 오늘 소식에서 독자가 기억할 한 가지, 1~2문장")


def write_post(client, items):
    blocks = []
    for it in items:
        parts = [f"### {it['id']} | 출처: {it['source']}", f"제목: {it['title']}"]
        if it.get("hn_id"):
            parts.append(f"HN 반응: {it['points']}점, 댓글 {it['num_comments']}개")
        for r in it.get("related", []):
            parts.append(f"같은 소식의 다른 출처: [{r['source']}] {r['title']}" + (f" — {r['summary']}" if r["summary"] else ""))
        if it["summary"]:
            parts.append(f"피드 요약: {it['summary']}")
        parts.append("원문 발췌:\n" + (it["article_text"] or "(원문을 가져오지 못함)"))
        if it["comments"]:
            parts.append("HN 상위 댓글:\n" + "\n".join(f"- {c}" for c in it["comments"]))
        blocks.append("\n".join(parts))

    system = (
        "너는 매일 아침 AI 브리핑을 쓰는 에디터다. " + AUDIENCE + "\n\n"
        "규칙:\n"
        "- 오직 제공된 자료(제목, 피드 요약, 원문 발췌, HN 댓글)에 있는 내용만 쓴다. "
        "자료에 없는 수치, 기능, 가격, 반응을 지어내지 않는다. 확실하지 않으면 쓰지 않는다.\n"
        "- 원문을 가져오지 못한 항목은 제목과 요약에서 확인되는 만큼만 짧게 쓴다. "
        "단, '원문을 가져오지 못했다', '피드 요약에 따르면' 같은 작성 과정 이야기는 본문에 쓰지 않는다.\n"
        "- community는 HN 댓글이 제공된 항목에서만, 실제 댓글 내용을 근거로 쓴다.\n"
        "- what/why_it_matters는 비개발자도 이해할 수 있게 쉬운 말로 쓴다. 기술적인 내용은 dev_notes로 보낸다.\n"
        "- 담백하고 신뢰 가는 톤. 과장, 감탄사, 광고체 금지. 존댓말(~습니다/~해요 혼용 없이 ~습니다).\n"
        "- 제공된 항목은 모두 다루되, 중요한 순서로 배치한다."
    )
    user = "오늘 다룰 자료:\n\n" + "\n\n".join(blocks)
    return claude_parse(client, system, user, Post, effort="high")


# ---------------------------------------------------------------------------
# 5. 렌더링 & 저장
# ---------------------------------------------------------------------------

def render_markdown(post, items_by_id):
    out = [post.intro, ""]
    for n, item in enumerate(post.items, 1):
        src = items_by_id.get(item.id)
        if not src:
            continue
        out += [f"## {n}. {item.headline}", ""]
        slug = CATEGORY_SLUGS[item.category]
        out += [f"<a class=\"tag\" href=\"../../category/{slug}/\">{item.category}</a> <span class=\"src\">{src['source']}</span>", ""]
        out += [item.what, ""]
        out += [f"**나에게 달라지는 점** {item.why_it_matters}", ""]
        if item.try_it:
            out += [f"**써보려면** {item.try_it}", ""]
        if item.community:
            out += [f"> 💬 **커뮤니티 반응** {item.community}", ""]
        if item.dev_notes:
            out += ["<details>", "<summary>개발자를 위한 메모</summary>", "", item.dev_notes, "", "</details>", ""]
        links = [f"[원문 보기]({src['url']})"]
        if src.get("hn_link") and src["hn_link"] != src["url"]:
            links.append(f"[HN 토론 {src.get('num_comments', 0)}개]({src['hn_link']})")
        links += [f"[{a['source']}]({a['url']})" for a in src.get("also", [])]
        out += ["🔗 " + " · ".join(links), ""]
    out += ["---", "", f"**오늘의 한 줄** {post.takeaway}", ""]
    return "\n".join(out)


def yaml_single_quote(value):
    return "'" + value.replace("'", "''") + "'"


def load_dotenv(path=".env"):
    """로컬 실행용: 프로젝트 루트의 .env에서 환경변수를 읽는다 (이미 설정된 값은 덮어쓰지 않음)."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip("'\""))


def main():
    load_dotenv()
    # GitHub Actions 러너는 UTC로 돌기 때문에 날짜는 항상 KST 기준으로 계산한다.
    today = datetime.datetime.now(KST).date()

    # 오늘 글이 이미 있으면 다시 쓰지 않는다 (cron이 늦게 돌거나 수동 실행이 겹쳐도 덮어쓰지 않게).
    # 다시 만들고 싶으면 FORCE=1
    existing = os.path.join(BLOG_DIR, f"{today.isoformat()}-ai-tools.md")
    if os.path.exists(existing) and not os.environ.get("FORCE") and not os.environ.get("DRY_RUN"):
        print(f"{existing} 이(가) 이미 있어서 오늘은 건너뜁니다. (다시 만들려면 FORCE=1)")
        return

    candidates = collect_candidates()
    print(f"후보 {len(candidates)}개 수집")
    if os.environ.get("DRY_RUN"):
        for c in candidates:
            print(f"  {c['id']:>4} [{c['source']}] {c['title']}")
        return
    if not candidates:
        print("오늘은 후보가 없어서 포스트를 건너뜁니다.")
        return

    import anthropic  # DRY_RUN에서는 SDK/키 없이도 돌 수 있게 여기서 import

    client = anthropic.Anthropic()  # ANTHROPIC_API_KEY 환경변수 사용

    picked = select_items(client, candidates)
    print(f"선별 {len(picked)}개: " + ", ".join(p["title"] for p in picked))
    if not picked:
        print("선별된 항목이 없어서 포스트를 건너뜁니다.")
        return

    enrich(picked)
    post = write_post(client, picked)

    items_by_id = {p["id"]: p for p in picked}
    body = render_markdown(post, items_by_id)
    frontmatter = (
        "---\n"
        f"title: {yaml_single_quote(post.title)}\n"
        f"description: {yaml_single_quote(post.description)}\n"
        f"pubDate: '{today.strftime('%b %d %Y')}'\n"
        "---\n\n"
    )
    os.makedirs(BLOG_DIR, exist_ok=True)
    md_path = f"{BLOG_DIR}/{today.isoformat()}-ai-tools.md"
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(frontmatter + body)

    # 구조화 데이터: 나중에 툴 디렉토리, 트렌드 페이지 등에 재활용
    os.makedirs(DATA_DIR, exist_ok=True)
    data = post.model_dump()
    for item in data["items"]:
        src = items_by_id.get(item["id"], {})
        item.update({k: src.get(k) for k in ("source", "title", "url", "hn_link", "points", "num_comments", "also")})
    with open(f"{DATA_DIR}/{today.isoformat()}.json", "w", encoding="utf-8") as f:
        json.dump({"date": today.isoformat(), **data}, f, ensure_ascii=False, indent=2)

    print(f"작성 완료: {md_path}")


if __name__ == "__main__":
    main()
