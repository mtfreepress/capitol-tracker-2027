import { getCalendarTableFiles } from '../../../../../src/lib/calendar';

export function getStaticPaths() {
  return [...getCalendarTableFiles()].map(([hash, bills]) => ({ params: { hash }, props: { bills } }));
}
export function GET({ props }) {
  return new Response(JSON.stringify(props.bills), { headers: { 'Content-Type': 'application/json' } });
}
