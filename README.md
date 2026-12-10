# 오늘의 AI — 자동 블로그

매일 아침 여러 소스에서 AI 소식을 모아, Claude API가 "AI를 일에 쓰는 사람"을 위한 한국어 브리핑을 써서
자동으로 블로그에 올리는 프로젝트입니다. 누구나 읽는 쉬운 요약을 기본으로, 개발자용 내용은 접어서 따로 보여줍니다. **한번 세팅하면 그 뒤로는 손댈 일이 거의 없습니다.**

Astro로 만든 정적 사이트이며, GitHub Actions가 매일 글을 쓰고 빌드해서 GitHub Pages에 배포합니다.

## 어떻게 도나요

```
GitHub Actions (매일 새벽, 크론)
   → scripts/generate_post.py 실행
     → 수집: Hacker News + 공식 블로그(OpenAI, Google, DeepMind, Hugging Face)
             + IT 매체(The Verge, TechCrunch) + Product Hunt + GeekNews (모두 무료, 키 불필요)
     → 선별: Claude가 후보 50여 개 중 오늘 다룰 5~7개 선정
     → 보강: 선정된 항목의 원문 본문과 HN 상위 댓글을 실제로 가져옴
     → 작성: 가져온 자료만 근거로 Claude가 글 작성 (링크는 수집 데이터에서 직접 붙임)
     → src/content/blog/에 마크다운, data/posts/에 구조화 데이터(JSON) 저장
   → 자동 커밋 & 푸시
   → Astro 빌드 (npm run build)
   → GitHub Pages에 자동 배포
```

## 세팅 방법 (처음 한 번만 하면 됩니다)

### 1. GitHub 저장소 만들기
- GitHub에서 새 저장소 생성 (예: `ai-tool-blog`)
- 이 폴더 전체를 그 저장소에 push

```bash
cd ai-tool-blog
git init
git add .
git commit -m "init"
git branch -M main
git remote add origin https://github.com/내아이디/ai-tool-blog.git
git push -u origin main
```

### 2. Anthropic API 키를 GitHub Secret으로 등록
1. 저장소 페이지 → **Settings → Secrets and variables → Actions**
2. **New repository secret** 클릭
3. Name: `ANTHROPIC_API_KEY`
4. Value: 본인의 Anthropic API 키 (console.anthropic.com에서 발급)

### 3. GitHub Pages 켜기 — "GitHub Actions"로 설정
1. 저장소 페이지 → **Settings → Pages**
2. Source를 **GitHub Actions**로 선택 (Jekyll 시절의 "Deploy from a branch"가 아닙니다!)
3. 몇 분 후 `https://내아이디.github.io/저장소이름/` 에서 블로그 확인 가능

### 4. 저장소 이름이 `ai-tool-blog`가 아니라면
`astro.config.mjs`의 `site`와 `base` 값을 본인의 GitHub 아이디/저장소 이름에 맞게 수정하세요.

```js
export default defineConfig({
  site: 'https://내아이디.github.io',
  base: '/저장소이름/',
  ...
});
```

### 5. 잘 도는지 수동으로 먼저 테스트
- 저장소 → **Actions** 탭 → `Daily AI tool post` 워크플로우 선택 → **Run workflow** 버튼으로 바로 1회 실행해볼 수 있습니다.
- 문제없이 돌면 `src/content/blog/` 폴더에 오늘 날짜 파일이 생기고, 빌드 후 블로그에 반영됩니다.

## 로컬에서 미리보기

```bash
npm install
npm run dev
```

Node.js 20 이상이 필요합니다 (권장: 22 이상).

## 이후 운영
- **아무것도 안 해도 매일 자동으로 올라갑니다.** (한국시간 오전 8시)
- 독자층과 톤은 `scripts/generate_post.py`의 `AUDIENCE`, `select_items()`, `write_post()` 안 프롬프트에서 바꿉니다.
- 소스는 `HN_KEYWORDS`와 `RSS_FEEDS` 리스트에서 추가하거나 뺄 수 있습니다.
- API 호출 없이 수집 결과만 보려면: `DRY_RUN=1 python scripts/generate_post.py`
- 디자인을 바꾸고 싶으면 `src/components/`, `src/styles/global.css`, `src/layouts/BlogPost.astro`를 수정하세요.

## 주의할 점
- 최근 7일 글에서 이미 다룬 링크는 자동으로 제외해서 같은 소식이 반복되지 않게 합니다.
- 하루 API 비용은 Claude Opus 5.5 기준 대략 $0.1~0.3 수준입니다 (선별 1회 + 작성 1회).
- 완전 방치보다는, 초반 1~2주는 매일 글이 잘 나오는지 한 번씩 확인하는 걸 권장합니다.
