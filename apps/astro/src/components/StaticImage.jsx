// Shared React components use Next's unoptimized Image API. Astro needs only HTML.
export default function StaticImage({ src, alt, width, height, priority, unoptimized, loader, quality, placeholder, blurDataURL, ...props }) {
  const image = typeof src === 'string' ? { src } : src;
  return <img src={image.src} alt={alt} width={width ?? image.width} height={height ?? image.height}
    loading={priority ? 'eager' : 'lazy'} decoding="async" {...props} />;
}
