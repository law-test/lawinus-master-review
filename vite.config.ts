import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';
import {readFileSync} from 'node:fs';

// 판본 식별자와 쪽수는 자료 생성기가 쓴 src/data/edition-meta.json 한 곳에서만 읽는다.
const meta = JSON.parse(readFileSync(new URL('./src/data/edition-meta.json', import.meta.url), 'utf8'));

export default defineConfig({
  plugins: [react(), {
    name: 'edition-meta',
    transformIndexHtml: html => html.replaceAll('%EDITION%', meta.edition).replaceAll('%PAGES%', String(meta.pages)),
  }],
  base: './',
  build: {outDir: 'dist', sourcemap: false},
  server: {host: '127.0.0.1'},
  preview: {host: '127.0.0.1'},
});
