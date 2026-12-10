import { type CollectionEntry, getCollection } from 'astro:content';

export type Post = CollectionEntry<'blog'>;

/** 모든 글, 최신순 */
export async function getPosts(): Promise<Post[]> {
	return (await getCollection('blog')).sort((a, b) => b.data.pubDate.valueOf() - a.data.pubDate.valueOf());
}

/** 데일리 브리핑만, 최신순 */
export async function getDailies(): Promise<Post[]> {
	return (await getPosts()).filter((p) => p.data.kind === 'daily');
}

/** 데일리 브리핑의 호수 (첫 글이 제1호). 주간 글이면 undefined */
export async function issueNumber(id: string): Promise<number | undefined> {
	const dailies = await getDailies();
	const idx = dailies.findIndex((p) => p.id === id);
	return idx === -1 ? undefined : dailies.length - idx;
}

/** 글 id('2026-12-10-ai-tools')와 같은 날짜의 구조화 데이터 */
export async function getBriefing(id: string) {
	const briefings = await getCollection('briefings');
	return briefings.find((b) => id.startsWith(b.data.date));
}

/** 12월 10일 (목) */
export const shortDate = (d: Date) =>
	d.toLocaleDateString('ko-KR', { month: 'long', day: 'numeric', weekday: 'short' });

/** 2026년 12월 10일 목요일 */
export const longDate = (d: Date) =>
	d.toLocaleDateString('ko-KR', { year: 'numeric', month: 'long', day: 'numeric', weekday: 'long' });

/** 'YYYY-MM-DD' → Date (로컬 자정) */
export const parseIsoDate = (iso: string) => {
	const [y, m, d] = iso.split('-').map(Number);
	return new Date(y, m - 1, d);
};
