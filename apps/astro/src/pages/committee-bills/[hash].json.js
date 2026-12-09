import { getCommitteeTableFiles } from '../../../../../src/lib/committee';

export function getStaticPaths() {
  return [...getCommitteeTableFiles()].map(([hash, bills]) => ({ params: { hash }, props: { bills } }));
}

export function GET({ props }) {
  return new Response(JSON.stringify(props.bills), { headers: { 'Content-Type': 'application/json' } });
}
