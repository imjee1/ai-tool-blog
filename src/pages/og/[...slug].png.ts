/**
 * 공유 미리보기 이미지(1200×630) — 빌드할 때 글마다 PNG로 만든다.
 * /og/<글 id>.png, 그리고 홈·목록 같은 일반 페이지용 /og/default.png
 * satori로 SVG를 만들고 sharp로 PNG로 바꾼다. 폰트는 src/assets/fonts에 넣어 둔 Pretendard를 쓴다.
 */
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import type { APIRoute, GetStaticPaths } from 'astro';
import satori from 'satori';
import sharp from 'sharp';
import { SITE_TITLE } from '../../consts';
import { getBriefing, getDailies, getPosts, type Post } from '../../lib/posts';

const C = {
	bg: '#0b0c0f',
	ink: '#f2f3f5',
	soft: '#c8ccd3',
	muted: '#8b929d',
	line: '#2a2e36',
	chip: '#1a1d23',
	brand: 'linear-gradient(135deg, #4353ff 0%, #8f5cff 55%, #ff6fa7 100%)',
	glow:
		'radial-gradient(circle at 8% 0%, rgba(67,83,255,0.45) 0%, rgba(67,83,255,0) 45%), radial-gradient(circle at 100% 20%, rgba(255,111,167,0.28) 0%, rgba(255,111,167,0) 40%)',
};

const font = (file: string) => readFileSync(resolve('src/assets/fonts', file));
let fonts: Parameters<typeof satori>[1]['fonts'] | undefined;
const loadFonts = () =>
	(fonts ??= [
		{ name: 'P', data: font('Pretendard-ExtraBold.otf'), weight: 800, style: 'normal' },
		{ name: 'P', data: font('Pretendard-Bold.otf'), weight: 700, style: 'normal' },
		{ name: 'P', data: font('Pretendard-Medium-subset.otf'), weight: 500, style: 'normal' },
	]);

// satori용 최소 JSX 대체: h('div', {style}, ...children)
type Node = { type: string; props: Record<string, unknown> };
const h = (type: string, style: Record<string, unknown>, ...children: (Node | string | false | undefined)[]): Node => ({
	type,
	props: { style: { display: 'flex', boxSizing: 'border-box', ...style }, children: children.filter(Boolean) },
});

const pad = (n: number) => String(n).padStart(2, '0');
const dot = (d: Date) => `${d.getFullYear()}.${pad(d.getMonth() + 1)}.${pad(d.getDate())}`;

const frame = (...children: Node[]) =>
	h(
		'div',
		{
			width: 1200,
			height: 630,
			flexDirection: 'column',
			padding: '52px 64px 46px',
			backgroundColor: C.bg,
			backgroundImage: C.glow,
			color: C.ink,
			fontFamily: 'P',
		},
		...children,
	);

const logo = (size = 30) =>
	h(
		'div',
		{ alignItems: 'center', gap: size * 0.4 },
		h(
			'div',
			{
				width: size * 1.45,
				height: size * 1.45,
				borderRadius: size * 0.4,
				backgroundImage: C.brand,
				alignItems: 'center',
				justifyContent: 'center',
				fontSize: size * 0.62,
				fontWeight: 800,
				color: 'white',
				letterSpacing: -1,
			},
			'AI',
		),
		h('div', { fontSize: size, fontWeight: 800, letterSpacing: -1.2 }, SITE_TITLE),
	);

const chip = (text: string, gradient = false) =>
	h(
		'div',
		{
			padding: '6px 16px',
			borderRadius: 999,
			fontSize: 20,
			fontWeight: 700,
			color: 'white',
			...(gradient ? { backgroundImage: C.brand } : { backgroundColor: C.chip, border: `1.5px solid ${C.line}` }),
		},
		text,
	);

const footer = (left = 'AI를 일에 쓰는 사람을 위한 5분 브리핑') =>
	h(
		'div',
		{ justifyContent: 'space-between', alignItems: 'center', fontSize: 21, fontWeight: 500, color: C.muted },
		h('div', {}, left),
		h('div', { fontWeight: 700, color: C.soft }, 'imjee1.github.io/ai-tool-blog'),
	);

function postCard(post: Post, issue: number | undefined, headlines: string[]): Node {
	const isWeekly = post.data.kind === 'weekly';
	const title = post.data.title;
	const titleSize = title.length <= 28 ? 62 : title.length <= 44 ? 54 : 48;

	return frame(
		h(
			'div',
			{ justifyContent: 'space-between', alignItems: 'center' },
			logo(30),
			h(
				'div',
				{ gap: 10, alignItems: 'center' },
				chip(isWeekly ? 'WEEKLY TOP 5' : 'DAILY', isWeekly),
				chip(issue ? `No.${issue} · ${dot(post.data.pubDate)}` : dot(post.data.pubDate)),
			),
		),
		h(
			'div',
			{ flexDirection: 'column', flexGrow: 1, justifyContent: 'center', paddingBottom: 8 },
			h(
				'div',
				{ fontSize: titleSize, wordBreak: 'keep-all', fontWeight: 800, lineHeight: 1.25, letterSpacing: -2.2, lineClamp: 2, display: 'block' },
				title,
			),
			headlines.length > 0
				? h(
						'div',
						{ flexDirection: 'column', gap: 12, marginTop: 30 },
						...headlines.slice(0, 3).map((t, i) =>
							h(
								'div',
								{ alignItems: 'center', gap: 16 },
								h(
									'div',
									{
										width: 34,
										height: 34,
										borderRadius: 10,
										alignItems: 'center',
										justifyContent: 'center',
										fontSize: 17,
										fontWeight: 800,
										color: 'white',
										...(i === 0 ? { backgroundImage: C.brand } : { backgroundColor: C.chip, border: `1.5px solid ${C.line}` }),
									},
									String(i + 1),
								),
								h(
									'div',
									{ fontSize: 25, fontWeight: 700, color: C.soft, flex: 1, overflow: 'hidden', whiteSpace: 'nowrap', textOverflow: 'ellipsis', display: 'block' },
									t,
								),
							),
						),
					)
				: h(
						'div',
						{ fontSize: 28, wordBreak: 'keep-all', fontWeight: 500, lineHeight: 1.55, color: C.muted, marginTop: 22, lineClamp: 2, display: 'block' },
						post.data.description,
					),
		),
		footer(),
	);
}

function defaultCard(): Node {
	return frame(
		logo(30),
		h(
			'div',
			{ flexDirection: 'column', flexGrow: 1, justifyContent: 'center' },
			h('div', { fontSize: 76, fontWeight: 800, lineHeight: 1.18, letterSpacing: -3.5 }, 'AI를 일에 쓰는 사람을 위한'),
			h(
				'div',
				{ fontSize: 76, fontWeight: 800, lineHeight: 1.18, letterSpacing: -3.5, backgroundImage: C.brand, backgroundClip: 'text', color: 'transparent' },
				'5분 브리핑',
			),
			h('div', { fontSize: 28, fontWeight: 500, color: C.muted, marginTop: 24 }, '무엇이 나왔고, 나에게 뭐가 달라지는지'),
		),
		footer('매일 아침 8시 업데이트'),
	);
}

export const getStaticPaths = (async () => {
	const posts = await getPosts();
	return [{ params: { slug: 'default' }, props: { post: undefined } }, ...posts.map((post) => ({ params: { slug: post.id }, props: { post } }))];
}) satisfies GetStaticPaths;

export const GET: APIRoute = async ({ props }) => {
	const post = (props as { post?: Post }).post;
	let card: Node;
	if (!post) {
		card = defaultCard();
	} else {
		const dailies = await getDailies();
		const idx = dailies.findIndex((p) => p.id === post.id);
		const issue = idx === -1 ? undefined : dailies.length - idx;
		const briefing = post.data.kind === 'daily' ? await getBriefing(post.id) : undefined;
		card = postCard(post, issue, briefing?.data.items.map((i) => i.headline) ?? []);
	}
	const svg = await satori(card as never, { width: 1200, height: 630, fonts: loadFonts() });
	const png = await sharp(Buffer.from(svg)).png({ compressionLevel: 9 }).toBuffer();
	return new Response(new Uint8Array(png), { headers: { 'Content-Type': 'image/png' } });
};
