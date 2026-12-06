/**
 * Demo deploys (Vercel, stage 1 of docs/deploy.md): copy data/sample into the static build at
 * /sample, so the site works with no data host. Real deploys set PUBLIC_DATA_BASE instead.
 */
import { cpSync, existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const from = fileURLToPath(new URL('../../../data/sample', import.meta.url));
const to = fileURLToPath(new URL('../build/sample', import.meta.url));
if (process.env.PUBLIC_DATA_BASE?.startsWith('http')) {
	console.log(`PUBLIC_DATA_BASE is ${process.env.PUBLIC_DATA_BASE}: not bundling sample data`);
	process.exit(0);
}
if (!existsSync(fileURLToPath(new URL('../build/index.html', import.meta.url)))) {
	throw new Error('run vite build first');
}
cpSync(from, to, { recursive: true, filter: (p) => !p.endsWith('README.md') });
console.log(`copied sample data to ${to}`);
