"""
매주 일요일, 지난 7일 동안의 데일리 브리핑을 읽고 "이번 주 TOP 5" 글을 생성하는 스크립트.

- 매일 워크플로에서 실행되지만, 한국시간 일요일이 아니면 바로 종료한다. (WEEKLY_FORCE=1 이면 요일 무관 실행)
- 근거는 지난 7일 데일리 글 본문뿐이다. 원문 링크는 그 본문에 실제로 있던 링크만 쓴다.
- 결과: src/content/blog/YYYY-MM-DD-weekly.md (frontmatter kind: 'weekly')
"""

import datetime
import glob
import os
import re
import sys
from typing import List, Optional

from pydantic import BaseModel, Field

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from generate_post import BLOG_DIR, KST, claude_parse, load_dotenv, yaml_single_quote  # noqa: E402

MIN_DAILY_POSTS = 3


class WeeklyPick(BaseModel):
    date: str = Field(description="이 소식이 실린 데일리 브리핑 날짜 (자료에 있는 YYYY-MM-DD 그대로)")
    headline: str = Field(description="한국어 소제목")
    summary: str = Field(description="무슨 일이었는지 누구나 이해할 수 있게 2~3문장")
    why_top: str = Field(description="이번 주 TOP 5에 든 이유: 독자의 일에 주는 영향 1~2문장")
    url: Optional[str] = Field(default=None, description="원문 링크. 자료에 있는 URL 그대로만, 없으면 null")


class Weekly(BaseModel):
    title: str = Field(description="주간 글 제목. 이번 주를 관통하는 흐름을 담되 낚시성 금지")
    description: str = Field(description="미리보기용 한 문장 요약, 50자 내외")
    intro: str = Field(description="이번 주 AI 흐름 요약 2~3문장")
    picks: List[WeeklyPick] = Field(description="중요한 순서대로 정확히 5개")
    outro: str = Field(description="다음 주에 지켜볼 것 1~2문장 (자료에서 예고된 것만)")


def read_post(path):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    m = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S)
    if not m:
        return None, text
    title = re.search(r"^title: '(.*)'$", m.group(1), re.M)
    return (title.group(1).replace("''", "'") if title else None), m.group(2)


def main():
    load_dotenv()
    today = datetime.datetime.now(KST).date()
    if today.weekday() != 6 and not os.environ.get("WEEKLY_FORCE"):
        print("일요일이 아니라서 주간 글은 건너뜁니다.")
        return

    dates = [(today - datetime.timedelta(days=i)).isoformat() for i in range(6, -1, -1)]
    sources = []
    for d in dates:
        for path in glob.glob(f"{BLOG_DIR}/{d}-ai-tools.md"):
            title, body = read_post(path)
            sources.append({"date": d, "title": title, "body": body[:8000]})

    if len(sources) < MIN_DAILY_POSTS:
        print(f"이번 주 데일리 글이 {len(sources)}개뿐이라 주간 글은 건너뜁니다.")
        return

    import anthropic

    client = anthropic.Anthropic()
    material = "\n\n".join(f"### {s['date']} 브리핑: {s['title']}\n{s['body']}" for s in sources)
    system = (
        "너는 매주 일요일 'AI 주간 TOP 5'를 쓰는 편집장이다. 독자는 'AI를 일에 쓰는 한국 사람들'이다. "
        "기획자, 마케터, 디자이너, 학생, 직장인, 개발자가 섞여 있다.\n\n"
        "지난 7일 동안의 데일리 브리핑을 읽고, 이번 주 꼭 알아야 할 소식 5개를 골라라.\n"
        "기준: 독자의 일에 주는 영향이 크고 오래가는 것 > 업계 흐름을 바꾸는 큰 소식 > 화제성.\n"
        "규칙:\n"
        "- 제공된 브리핑에 있는 내용만 쓴다. 새 사실을 지어내지 않는다.\n"
        "- 같은 흐름의 여러 소식은 하나로 묶어도 된다. 이때 date는 가장 대표적인 날로 한다.\n"
        "- url은 자료에 나온 원문 링크를 그대로 복사한다. 확실하지 않으면 null.\n"
        "- 담백하고 신뢰 가는 톤, ~습니다체. 과장과 광고체 금지."
    )
    weekly = claude_parse(client, system, "이번 주 데일리 브리핑:\n\n" + material, Weekly, effort="high")

    valid_dates = {s["date"] for s in sources}
    out = [weekly.intro, ""]
    for n, p in enumerate(weekly.picks[:5], 1):
        out += [f"## {n}. {p.headline}", "", p.summary, "", f"**TOP 5에 든 이유** {p.why_top}", ""]
        links = []
        if p.date in valid_dates:
            links.append(f"[{int(p.date[5:7])}월 {int(p.date[8:10])}일 브리핑 보기](../{p.date}-ai-tools/)")
        # 링크 환각 방지: 데일리 글 본문에 실제로 있던 URL만 쓴다
        if p.url and p.url in material:
            links.append(f"[원문]({p.url})")
        if links:
            out += ["🔗 " + " · ".join(links), ""]
    out += ["---", "", f"**다음 주에 지켜볼 것** {weekly.outro}", ""]

    frontmatter = (
        "---\n"
        f"title: {yaml_single_quote(weekly.title)}\n"
        f"description: {yaml_single_quote(weekly.description)}\n"
        f"pubDate: '{today.strftime('%b %d %Y')}'\n"
        "kind: 'weekly'\n"
        "---\n\n"
    )
    path = f"{BLOG_DIR}/{today.isoformat()}-weekly.md"
    with open(path, "w", encoding="utf-8") as f:
        f.write(frontmatter + "\n".join(out))
    print(f"주간 글 작성 완료: {path}")


if __name__ == "__main__":
    main()
