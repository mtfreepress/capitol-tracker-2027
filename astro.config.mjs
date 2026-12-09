import { defineConfig } from 'astro/config';
import react from '@astrojs/react';
import { transformAsync } from '@babel/core';
import site from './config/site.cjs';

export default defineConfig({
  srcDir: './apps/astro/src',
  publicDir: './.artifacts/astro-public',
  outDir: './build-astro',
  cacheDir: './.artifacts/astro-cache',
  site: 'https://projects.montanafreepress.org',
  base: site.basePath || '/',
  trailingSlash: 'always',
  output: 'static',
  integrations: [react()],
  vite: {
    define: { 'process.env.BASE_PATH': JSON.stringify(site.basePath) },
    resolve: { alias: {
      'next/image': new URL('./apps/astro/src/components/StaticImage.jsx', import.meta.url).pathname,
    } },
    plugins: [{
      // Existing shared components use JSX in .js files and Emotion's css prop.
      // Transform only our source; leave dependency compilation to Astro/Vite.
      name: 'shared-react-jsx',
      enforce: 'pre',
      async transform(code, id) {
        if (!/\/src\/.*\.[jt]sx?$/.test(id) || id.includes('/node_modules/')) return;
        if (!id.endsWith('.js') && !id.endsWith('.jsx')) return;
        const result = await transformAsync(code, {
          filename: id, configFile: false, babelrc: false,
          plugins: [['@babel/plugin-transform-react-jsx', { runtime: 'automatic', importSource: '@emotion/react' }]],
        });
        return { code: result.code, map: result.map };
      },
    }],
  },
});
