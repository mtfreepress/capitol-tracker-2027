import fs from 'fs/promises';
import { fileURLToPath } from 'url';
import path from 'path';
import { writeJson } from '../../process/utils.js';
import { createRequire } from 'node:module';

const { sessionId } = createRequire(import.meta.url)('../../config/session.json');

// TODO: NEED TO ADD VOTES ONCE THEY START HAPPENING

const BILL_LIST_URL = `https://raw.githubusercontent.com/mtfreepress/legislative-interface/refs/heads/main/interface/list-bills-${sessionId}.json`;
const RAW_URL_BASE_BILLS = `https://raw.githubusercontent.com/mtfreepress/legislative-interface/main/process/cleaned/bills-${sessionId}/`;
const RAW_URL_BASE_ACTIONS = `https://raw.githubusercontent.com/mtfreepress/legislative-interface/main/process/cleaned/actions-${sessionId}/`;
const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const OUT_DIR = __dirname;


const fetchJson = async (url) => {
    const headers = process.env.GITHUB_TOKEN ? {
        'Authorization': `token ${process.env.GITHUB_TOKEN}`,
        'Accept': 'application/vnd.github.v3+json'
    } : {};

    const response = await fetch(url, { headers });
    if (!response.ok) {
        throw new Error(`Failed to fetch JSON from ${url}, status: ${response.status}`);
    }
    return await response.json();
};

const createFolderIfNotExists = async folderPath => {
    try {
        await fs.mkdir(folderPath, { recursive: true });
        // console.log(`Created folder: ${folderPath}`);
    } catch (error) {
        if (error.code !== 'EEXIST') {
            throw error;
        }
    }
};

const downloadFile = async (url, fileName, folderPath) => {
    try {
        const response = await fetch(url);
        if (response.status === 404) {
            console.warn(`File not found at ${url}`);
            return false;
        }
        if (!response.ok) {
            throw new Error(`Failed to fetch URL: ${url}, status: ${response.status}`);
        }
        const data = await response.json();
        const outputPath = path.join(folderPath, fileName);
        await writeJson(outputPath, data);
        return true;
    } catch (error) {
        console.error(`Error downloading ${fileName}:`, error.code || error.message || 'Unknown error');
        return false;
    }
};

// Process bills in batches to avoid overwhelming the connection
const processBatch = async (bills, batchSize = 10) => {
    const results = [];
    for (let i = 0; i < bills.length; i += batchSize) {
        const batch = bills.slice(i, i + batchSize);
        console.log(`Processing batch ${Math.floor(i / batchSize) + 1}/${Math.ceil(bills.length / batchSize)} (${batch.length} bills)`);
        
        const batchPromises = batch.map(async (bill) => {
            const billIdentifier = `${bill.billType}-${bill.billNumber}`;
            const folderPath = path.join(OUT_DIR, billIdentifier);

            await createFolderIfNotExists(folderPath);

            // Try direct downloads instead of checking API first
            const billFileName = `${billIdentifier}-data.json`;
            const actionFileName = `${billIdentifier}-actions.json`;

            const billFileUrl = `${RAW_URL_BASE_BILLS}${billFileName}`;
            const actionFileUrl = `${RAW_URL_BASE_ACTIONS}${actionFileName}`;

            const billDownloaded = await downloadFile(billFileUrl, billFileName, folderPath);
            const actionDownloaded = await downloadFile(actionFileUrl, actionFileName, folderPath);

            return [billDownloaded, actionDownloaded];
        });

        const batchResults = await Promise.all(batchPromises);
        results.push(...batchResults);
    }
    return results;
};

const main = async () => {
    try {
        console.log('Fetching bill list...');
        const billList = await fetchJson(BILL_LIST_URL);
        console.log(`Found ${billList.length} bills to download`);
        
        await processBatch(billList, 10); // Process 10 bills at a time
        
        console.log('Download complete!');
    } catch (error) {
        console.error('Error:', error.message);
        process.exit(1);
    }
};

main();
