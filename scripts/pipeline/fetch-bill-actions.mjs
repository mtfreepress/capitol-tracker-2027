import { mkdir, readFile, rename, rm, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const DEFAULT_BASE =
  'https://raw.githubusercontent.com/mtfreepress/legislative-interface-2027/refs/heads/main';
const DEFAULT_OUTPUT = 'src/data/bills';

export const billIdentifier = bill => `${bill.billType}-${bill.billNumber}`;

export const parseConcurrency = value => {
  const concurrency = Number.parseInt(value, 10);
  if (!Number.isInteger(concurrency) || concurrency < 1 || concurrency > 64) {
    throw new Error(`Invalid action download concurrency: ${value}`);
  }
  return concurrency;
};

const requestHeaders = () => {
  if (!process.env.GITHUB_TOKEN) return {};
  return {
    Authorization: `token ${process.env.GITHUB_TOKEN}`,
    Accept: 'application/vnd.github.v3+json',
  };
};

const fetchWithRetry = async (url, attempts = 3) => {
  let lastError;
  for (let attempt = 1; attempt <= attempts; attempt += 1) {
    try {
      const response = await fetch(url, {
        headers: requestHeaders(),
        signal: AbortSignal.timeout(30_000),
      });
      if (!response.ok) {
        throw new Error(`${response.status} ${response.statusText}`);
      }
      return Buffer.from(await response.arrayBuffer());
    } catch (error) {
      lastError = error;
      if (attempt < attempts) {
        await new Promise(resolve => setTimeout(resolve, 500 * attempt));
      }
    }
  }
  throw new Error(`Failed to fetch ${url}: ${lastError.message}`);
};

const writeIfChanged = async (destination, contents) => {
  try {
    const existing = await readFile(destination);
    if (existing.equals(contents)) return false;
  } catch (error) {
    if (error.code !== 'ENOENT') throw error;
  }

  const temporary = `${destination}.tmp-${process.pid}-${crypto.randomUUID()}`;
  try {
    await writeFile(temporary, contents);
    await rename(temporary, destination);
  } finally {
    await rm(temporary, { force: true });
  }
  return true;
};

export const downloadBillActions = async ({
  baseUrl = DEFAULT_BASE,
  outputDirectory = DEFAULT_OUTPUT,
  concurrency = 16,
} = {}) => {
  const listContents = await fetchWithRetry(`${baseUrl}/interface/list-bills-2.json`);
  const bills = JSON.parse(listContents.toString('utf8'));
  const identifiers = bills.map(billIdentifier);
  const output = path.resolve(outputDirectory);
  await mkdir(output, { recursive: true });

  console.log(`Downloading actions for ${identifiers.length} bills (${concurrency} concurrent)...`);

  let nextIndex = 0;
  let completed = 0;
  let changed = 0;
  const started = performance.now();

  const worker = async () => {
    while (true) {
      const index = nextIndex;
      nextIndex += 1;
      if (index >= identifiers.length) return;

      const identifier = identifiers[index];
      const fileName = `${identifier}-actions.json`;
      const contents = await fetchWithRetry(`${baseUrl}/output/data/bills/${fileName}`);
      if (await writeIfChanged(path.join(output, fileName), contents)) changed += 1;

      completed += 1;
      if (completed % 100 === 0 || completed === identifiers.length) {
        const elapsedSeconds = (performance.now() - started) / 1000;
        console.log(
          `Bill actions: ${completed}/${identifiers.length} ` +
          `(${changed} changed, ${elapsedSeconds.toFixed(1)}s)`,
        );
      }
    }
  };

  await Promise.all(Array.from({ length: Math.min(concurrency, identifiers.length) }, worker));
  return { total: identifiers.length, changed };
};

const isMain = process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href;
if (isMain) {
  const concurrency = parseConcurrency(process.env.CAPITOL_ACTION_CONCURRENCY ?? '16');
  await downloadBillActions({ concurrency });
}
