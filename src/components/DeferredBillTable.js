import React, { useCallback, useState } from 'react';
import BillTable from './BillTable';

export default function DeferredBillTable({ initialBills, totalCount, url, ...options }) {
  const [bills, setBills] = useState(initialBills);
  const loadBills = useCallback(async () => {
    const response = await fetch(url);
    if (!response.ok) throw new Error(`Bill list request failed: ${response.status}`);
    const rows = await response.json();
    if (!Array.isArray(rows) || rows.length !== totalCount || rows.some(row => !Array.isArray(row) || row[0] !== 2 || typeof row[3] !== 'string')) {
      throw new Error('Invalid committee bill list');
    }
    setBills(rows);
  }, [url, totalCount]);
  return <div data-bills-url={url || undefined}>
    <BillTable bills={bills} totalCount={totalCount} loadBills={url ? loadBills : undefined} {...options} />
  </div>;
}
