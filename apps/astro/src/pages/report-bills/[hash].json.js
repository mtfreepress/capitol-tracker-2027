import { BILL_REPORTS, getBillReport } from '../../../../../src/lib/reports';
export function getStaticPaths() {
  const files = new Map(BILL_REPORTS.map(key => { const { table } = getBillReport(key); return [table.url.split('/').pop().replace('.json', ''), table.bills]; }));
  return [...files].map(([hash, rows]) => ({ params: { hash }, props: { rows } }));
}
export function GET({ props }) {
  return new Response(JSON.stringify(props.rows), { headers: { 'Content-Type': 'application/json' } });
}
