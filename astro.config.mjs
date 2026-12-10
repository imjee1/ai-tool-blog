// @ts-check

import mdx from '@astrojs/mdx';
import sitemap from '@astrojs/sitemap';
import { defineConfig } from 'astro/config';

/** "## 1. 제목" 처럼 번호로 시작하는 h2에 id="item-1"을 붙인다 (홈에서 항목으로 바로 이동) */
function rehypeItemAnchors() {
	const textOf = (node) =>
		node.type === 'text' ? node.value : (node.children ?? []).map(textOf).join('');
	const walk = (node) => {
		if (node.type === 'element' && node.tagName === 'h2') {
			const m = textOf(node).match(/^\s*(\d+)\.\s/);
			if (m) node.properties = { ...node.properties, id: `item-${m[1]}` };
		}
		for (const child of node.children ?? []) walk(child);
	};
	return (tree) => walk(tree);
}

// https://astro.build/config
export default defineConfig({
	site: 'https://imjee1.github.io',
	base: '/ai-tool-blog/',
	integrations: [mdx(), sitemap()],
	markdown: {
		rehypePlugins: [rehypeItemAnchors],
	},
});
