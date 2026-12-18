import path from 'node:path';
import sharp from 'sharp';

const publicRoot = path.resolve(process.cwd(), 'public');
const dimensions = new Map();

export async function socialImageDimensions(image, root = publicRoot) {
  const file = path.resolve(root, image);
  const relative = path.relative(path.resolve(root), file);
  if (!relative || relative.startsWith('..') || path.isAbsolute(relative)) {
    throw new Error('Social image must be a file inside public/');
  }
  if (!dimensions.has(file)) {
    dimensions.set(file, sharp(file).metadata().then(({ width, height }) => {
      if (!width || !height) throw new Error('Social image has no usable dimensions');
      return { width, height };
    }));
  }
  return dimensions.get(file);
}
