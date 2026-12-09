import { readFileSync } from 'node:fs';
import site from './config/site.cjs';

const currentBasePath = site.basePath;

const normalizeAssetPrefix = value => {
    const trimmed = value?.trim();
    return trimmed ? trimmed.replace(/\/+$/, '') : undefined;
};

const currentAssetPrefix = normalizeAssetPrefix(process.env.CAPITOL_ASSET_PREFIX);

const getReleaseId = () => {
    try {
        return JSON.parse(readFileSync('.artifacts/current.json', 'utf8')).releaseId;
    } catch {
        return process.env.GITHUB_SHA || 'local-development';
    }
};

/** @type {import('next').NextConfig} */
const nextConfig = {
    output: 'export',
    generateBuildId: async () => getReleaseId(),
    distDir: 'build',
    assetPrefix: currentAssetPrefix,
    basePath: currentBasePath,
    env: {
        BASE_PATH: currentBasePath,
    },
    trailingSlash: true,
    compiler: {
        emotion: true,
    },
    images: {
        unoptimized: true,
        // remotePatterns: [
        //     {
        //         protocol: 'https',
        //         hostname: 'projects.montanafreepress.org',
        //         port: '',
        //         pathname: '/**',
        //     }
        // ]
    },
};

export default nextConfig;
