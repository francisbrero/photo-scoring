import { defineConfig, type Plugin } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import path from 'path';

// Keep the report independent of the renderer's privileges and sidecar.
// Generate the same standalone file as evals.selection.report in Python.
function selectionReport(): Plugin {
  const fileName = 'selection-report.html';
  const read = (file: string) =>
    readFileSync(path.resolve(__dirname, '../../../evals/selection', file), 'utf8').replaceAll(
      '\r\n',
      '\n',
    );
  const render = () => {
    const fixed = '../../photo_score/triage/_twelve';
    const records = read(fixed + '.json');
    if (createHash('sha256').update(records).digest('hex') !== read(fixed + '.sha256').trim()) {
      throw new Error('The fixed travel comparison changed.');
    }
    return read('report.template.html')
      .replace('__TWELVE__', () => records.trim().replaceAll('<', '\\u003c'))
      .replace('__COMPARISONS__', () => read('comparisons.mjs'))
      .replace('__TRAVEL__', () => read('editor-results.json').trim().replaceAll('<', '\\u003c'))
      .replace('__RESERVE__', () => read('reserve-results.json').trim().replaceAll('<', '\\u003c'))
      .replace('__CONTENDERS__', () => read('contender-results.json').trim().replaceAll('<', '\\u003c'))
      .replace('__VISUAL__', () => read('visual-results.json').trim().replaceAll('<', '\\u003c'))
      .replace('__OPENING__', () => read('opening-results.json').trim().replaceAll('<', '\\u003c'))
      .replace('__COVERAGE__', () => read('coverage-results.json').trim().replaceAll('<', '\\u003c'))
      .replace('__HISTORY__', () => read('history-results.json').trim().replaceAll('<', '\\u003c'))
      .replace('__BENCHMARK__', () =>
        JSON.stringify(JSON.parse(read('results.json'))).replaceAll('<', '\\u003c'),
      );
  };
  return {
    name: 'selection-report',
    configureServer(server) {
      server.middlewares.use('/' + fileName, (_req, res) => {
        res.setHeader('Content-Type', 'text/html; charset=utf-8');
        res.end(render());
      });
    },
    generateBundle() {
      this.emitFile({ type: 'asset', fileName, source: render() });
    },
  };
}

export default defineConfig({
  plugins: [react(), tailwindcss(), selectionReport()],
  root: __dirname,
  base: './',
  build: {
    outDir: '../dist/renderer',
    emptyOutDir: true,
  },
  resolve: {
    alias: {
      '@': path.resolve(__dirname, 'src'),
    },
  },
  server: {
    port: 5174,
  },
});
