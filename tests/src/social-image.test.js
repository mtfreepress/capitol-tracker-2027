import { it, expect } from 'vitest';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import path from 'node:path';
import sharp from 'sharp';
import { socialImageDimensions } from '../../src/lib/social-image.server';

it('reads actual image dimensions for social metadata', async () => {
  const root = await mkdtemp(path.join(tmpdir(), 'capitol-social-'));
  try {
    await sharp({ create: { width: 64, height: 32, channels: 3, background: '#ffffff' } }).png().toFile(path.join(root, 'feature.png'));
    expect(await socialImageDimensions('feature.png', root)).toEqual({ width: 64, height: 32 });
    expect(await socialImageDimensions('feature.png', root)).toEqual({ width: 64, height: 32 });
  } finally { await rm(root, { recursive: true, force: true }); }
});

it('rejects social images outside the public asset root', async () => {
  await expect(socialImageDimensions('../private.png')).rejects.toThrow('inside public/');
});
