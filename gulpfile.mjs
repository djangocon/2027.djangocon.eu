import { src, dest, parallel, series, task, watch } from 'gulp';
import pjson from './package.json' with { type: 'json' };

import autoprefixer from 'autoprefixer';
import browserSyncLib from 'browser-sync';
import cssnano from 'cssnano';
import * as esbuild from 'esbuild';
import plumber from 'gulp-plumber';
import postcss from 'gulp-postcss';
import rename from 'gulp-rename';
import gulpSass from 'gulp-sass';
import * as dartSass from 'sass';
import gulUglifyES from 'gulp-uglify-es';

const browserSync = browserSyncLib.create();
const reload = browserSync.reload;
const sass = gulpSass(dartSass);
const uglify = gulUglifyES.default;

function pathsConfig() {
  const appName = `./${pjson.name}`;
  const vendorsRoot = 'node_modules';

  return {
    vendorsRoot,
    app: appName,
    templates: `${appName}/templates`,
    css: `${appName}/static/css`,
    sass: `${appName}/static/sass`,
    fonts: `${appName}/static/fonts`,
    images: `${appName}/static/images`,
    js: `${appName}/static/js`,
  };
}

const paths = pathsConfig();

function styles() {
  const processCss = [autoprefixer()];

  const minifyCss = [cssnano()];

  return src(['project', 'screen'].map((name) => `${paths.sass}/${name}.scss`))
    .pipe(
      sass({
        loadPaths: [paths.sass, paths.vendorsRoot],

        quietDeps: true,

        silenceDeprecations: ['import'],
      }).on('error', sass.logError),
    )
    .pipe(plumber())
    .pipe(postcss(processCss))
    .pipe(dest(paths.css))
    .pipe(rename({ suffix: '.min' }))
    .pipe(postcss(minifyCss))
    .pipe(dest(paths.css));
}

function scripts() {
  return src(
    ['project', 'head', 'consent', 'screen', 'tshirt'].map(
      (name) => `${paths.js}/${name}.js`,
    ),
  )
    .pipe(plumber())
    .pipe(uglify())
    .pipe(rename({ suffix: '.min' }))
    .pipe(dest(paths.js));
}

const vendorEntry = `
import Collapse from 'bootstrap/js/src/collapse.js';
import Dropdown from 'bootstrap/js/src/dropdown.js';
window.bootstrap = { Collapse, Dropdown };
`;

function vendorScripts() {
  const options = {
    stdin: { contents: vendorEntry, resolveDir: '.', loader: 'js' },
    bundle: true,
    format: 'iife',
    target: 'es2019',
    legalComments: 'eof',
    logLevel: 'warning',
  };
  return Promise.all([
    esbuild.build({ ...options, outfile: `${paths.js}/vendors.js` }),
    esbuild.build({
      ...options,
      minify: true,
      outfile: `${paths.js}/vendors.min.js`,
    }),
  ]);
}

function initBrowserSync() {
  browserSync.init(
    [`${paths.css}/*.css`, `${paths.js}/*.js`, `${paths.templates}/*.html`],
    {
      open: false,

      proxy: {
        target: 'django:8000',
        proxyReq: [
          function (proxyReq, req) {
            proxyReq.setHeader('Host', req.headers.host);
          },
        ],
      },

      snippetOptions: {
        rule: {
          match: /<\/head>/i,
          fn: (snippet, match) =>
            `<script async src="/browser-sync/browser-sync-client.js"></script>${match}`,
        },
      },
    },
  );
}

function watchPaths() {
  watch(`${paths.sass}/*.scss`, styles);
  watch(`${paths.templates}/**/*.html`).on('change', reload);
  watch([`${paths.js}/*.js`, `!${paths.js}/*.min.js`], scripts).on(
    'change',
    reload,
  );
}

const build = parallel(styles, scripts, vendorScripts);

const dev = parallel(initBrowserSync, watchPaths);

task('default', series(build, dev));
task('build', build);
task('dev', dev);
