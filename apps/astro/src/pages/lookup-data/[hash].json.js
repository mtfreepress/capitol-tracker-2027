import { getLandingFiles } from '../../../../../src/lib/landing';
export function getStaticPaths() {
  return [...getLandingFiles().lookups].map(([url, rows]) => ({ params: { hash: url.split('/').pop().replace('.json', '') }, props: { rows } }));
}
export function GET({ props }) {
  return new Response(JSON.stringify(props.rows), { headers: { 'Content-Type': 'application/json' } });
}
