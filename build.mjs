// Builds the committed CSS/JS under djangocon/static. `node build.mjs` builds
// once; `--watch` rebuilds on change and serves the site through browser-sync.
import { watch } from 'node:fs';
import { readFile, writeFile } from 'node:fs/promises';

import browserSync from 'browser-sync';
import * as esbuild from 'esbuild';
import * as sass from 'sass';

const STATIC = 'djangocon/static';
const SCRIPTS = ['project', 'head', 'consent'];

// esbuild adds the vendor prefixes these still need (-webkit-mask,
// -webkit-backdrop-filter, -webkit-user-select…).
const options = {
  minify: true,
  target: ['chrome111', 'edge111', 'firefox114', 'safari16.4'],
};

async function styles() {
  const { css } = sass.compile(`${STATIC}/sass/project.scss`, {
    loadPaths: ['node_modules'],
    quietDeps: true,
    silenceDeprecations: ['import'],
  });
  const { code } = await esbuild.transform(css, { ...options, loader: 'css' });
  await writeFile(`${STATIC}/css/project.min.css`, code);
}

async function script(name) {
  const source = await readFile(`${STATIC}/js/${name}.js`, 'utf8');
  const { code } = await esbuild.transform(source, {
    ...options,
    loader: 'js',
  });
  await writeFile(`${STATIC}/js/${name}.min.js`, code);
}

// Only the Bootstrap plugins the templates use.
function vendors() {
  return esbuild.build({
    ...options,
    stdin: {
      contents: `
        import Collapse from 'bootstrap/js/src/collapse.js';
        import Dropdown from 'bootstrap/js/src/dropdown.js';
        window.bootstrap = { Collapse, Dropdown };
      `,
      resolveDir: '.',
    },
    bundle: true,
    format: 'iife',
    legalComments: 'eof',
    logLevel: 'warning',
    outfile: `${STATIC}/js/vendors.min.js`,
  });
}

await Promise.all([styles(), ...SCRIPTS.map(script), vendors()]);

if (process.argv.includes('--watch')) {
  const rebuild = (task) =>
    task().catch((error) => console.error(error.message));

  watch(`${STATIC}/sass`, () => rebuild(styles));
  watch(`${STATIC}/js`, (_, file) => {
    const name = file?.replace(/\.js$/, '');
    if (SCRIPTS.includes(name)) rebuild(() => script(name));
  });

  // Proxies the django container; CSS changes are injected, the rest reloads.
  browserSync.create().init({
    files: [
      `${STATIC}/css/*.css`,
      `${STATIC}/js/*.min.js`,
      'djangocon/templates/**/*.html',
      'djangocon/content/**/*',
    ],
    proxy: {
      target: 'django:8000',
      proxyReq: [
        (proxyReq, req) => proxyReq.setHeader('Host', req.headers.host),
      ],
    },
    open: false,
    snippetOptions: {
      rule: {
        match: /<\/head>/i,
        fn: (snippet, match) =>
          `<script async src="/browser-sync/browser-sync-client.js"></script>${match}`,
      },
    },
  });
}
