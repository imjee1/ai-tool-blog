// Place any global data in this file.
// You can import this data from anywhere in your site by using the `import` keyword.

export const SITE_TITLE = '오늘의 AI';
export const SITE_DESCRIPTION = '매일 아침 5분, AI를 일에 쓰는 사람을 위한 브리핑 — 무엇이 나왔고, 나에게 뭐가 달라지는지.';

// 브리핑 카테고리. scripts/generate_post.py의 CATEGORY_SLUGS와 같게 유지할 것
export const CATEGORIES = [
	{ name: '새 서비스·기능', slug: 'new-features', blurb: '지금 써볼 수 있는 새 서비스와 기능 업데이트' },
	{ name: '모델·연구', slug: 'models-research', blurb: '새 AI 모델 출시와 주목할 연구' },
	{ name: '업계·정책', slug: 'industry-policy', blurb: '투자, 인수, 규제와 정책 변화' },
	{ name: '개발자 도구', slug: 'dev-tools', blurb: '개발자를 위한 도구와 오픈소스' },
	{ name: '생각해볼 거리', slug: 'perspectives', blurb: 'AI와 일하는 방식에 대한 관점과 논쟁' },
] as const;

export function categorySlug(name: string) {
	return CATEGORIES.find((c) => c.name === name)?.slug;
}

/** 'YYYY-MM-DD' 날짜 → 그날 브리핑 글 주소 */
export function dailyPostPath(base: string, date: string) {
	return `${base}blog/${date}-ai-tools/`;
}
