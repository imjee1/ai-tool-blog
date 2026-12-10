import { defineCollection } from 'astro:content';
import { glob } from 'astro/loaders';
import { z } from 'astro/zod';

const blog = defineCollection({
	// Load Markdown and MDX files in the `src/content/blog/` directory.
	loader: glob({ base: './src/content/blog', pattern: '**/*.{md,mdx}' }),
	// Type-check frontmatter using a schema
	schema: ({ image }) =>
		z.object({
			title: z.string(),
			description: z.string(),
			// Transform string to Date object
			pubDate: z.coerce.date(),
			updatedDate: z.coerce.date().optional(),
			heroImage: z.optional(image()),
			// 'daily'(기본) 또는 'weekly'(주간 TOP 5)
			kind: z.enum(['daily', 'weekly']).default('daily'),
		}),
});

// scripts/generate_post.py가 매일 data/posts/YYYY-MM-DD.json으로 저장하는 구조화 데이터
const briefings = defineCollection({
	loader: glob({ base: './data/posts', pattern: '*.json' }),
	schema: z.object({
		date: z.string(),
		title: z.string(),
		description: z.string(),
		intro: z.string(),
		takeaway: z.string(),
		items: z.array(
			z.object({
				id: z.string(),
				category: z.string(),
				headline: z.string(),
				what: z.string(),
				why_it_matters: z.string(),
				try_it: z.string().nullish(),
				community: z.string().nullish(),
				dev_notes: z.string().nullish(),
				source: z.string().nullish(),
				url: z.string().nullish(),
				hn_link: z.string().nullish(),
				num_comments: z.number().nullish(),
			}),
		),
	}),
});

export const collections = { blog, briefings };
