import { execFileSync } from 'node:child_process';
import { describe, expect, it } from 'vitest';

const readBasePath = value => execFileSync(process.execPath, [
  '-e', "process.stdout.write(require('./config/site.cjs').basePath)",
], {
  cwd: process.cwd(),
  env: { ...process.env, CAPITOL_BASE_PATH: value },
  stdio: ['ignore', 'pipe', 'pipe'],
}).toString();

describe('site base path', () => {
  it('supports a local prefix and root hosting', () => {
    expect(readBasePath('/capitol-local')).toBe('/capitol-local');
    expect(readBasePath('')).toBe('');
  });

  it.each(['relative', '/trailing/', '/x/../y', '//external.example', '/x?query'])('rejects invalid path %s', value => {
    expect(() => readBasePath(value)).toThrow();
  });
});
