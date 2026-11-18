import { createHash } from 'node:crypto';
import { compactBillTableRow, getBills, getArticles, getLawmakers, progressReportRow } from './server-data';
import { linkArticleTags } from './article-links';
import { basePath } from '../config/session';

export const BILL_REPORTS = ['bills-with-amendments-proposed', 'bills-with-fiscal-notes', 'bills-with-legal-notes', 'red-tape-relief-bills'];
const fieldFor = { 'bills-with-amendments-proposed': 'amendmentsUrl', 'bills-with-fiscal-notes': 'fiscalNoteUrl', 'bills-with-legal-notes': 'legalNoteUrl' };
export function getBillReport(key) {
  if (!BILL_REPORTS.includes(key)) throw new Error(`Unknown bill report: ${key}`);
  const source = getBills();
  const bills = (key === 'red-tape-relief-bills' ? source.filter(bill => bill.tags.includes('Red Tape Relief bills')) : source.filter(bill => bill[fieldFor[key]] !== null))
    .sort((a, b) => +a.identifier.slice(2) - +b.identifier.slice(2));
  const rows = bills.map(compactBillTableRow);
  const hash = createHash('sha256').update(JSON.stringify(rows)).digest('hex');
  const counts = ['first committee', 'first chamber', 'second chamber', 'governor'].map(step => bills.filter(bill => bill.progress.find(item => item.step === step)?.status === 'passed').length);
  return { key, counts, table: { bills: rows, displayLimit: 100, suppressCount: false, url: `${basePath}/report-bills/${hash}.json` } };
}
export const getReportArticles = () => linkArticleTags(getArticles(), getBills(), getLawmakers());
export const getProgressRows = () => getBills().map(progressReportRow);
