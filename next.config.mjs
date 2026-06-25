import { readFileSync } from 'node:fs';

const isProd = process.env.NODE_ENV === 'production'
const currentBasePath = '/capitol-tracker-2027'

const getReleaseId = () => {
    try {
        return JSON.parse(readFileSync('.artifacts/current.json', 'utf8')).releaseId;
    } catch {
        return process.env.GITHUB_SHA || 'local-development';
    }
};

// TODO: Fix HTTPS issue with assetPrefix

/** @type {import('next').NextConfig} */
const nextConfig = {
    output: 'export',
    generateBuildId: async () => getReleaseId(),
    distDir: 'build',
    assetPrefix: isProd ? 'https://projects.montanafreepress.org/capitol-tracker-2027' : undefined,
    // assetPrefix: 'http://projjects.montanafreepress.org/capitol-tracker-2027',
    // assetPrefix: 'http://localhost:3000/capitol-tracker-2027',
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
