import React, { useEffect, useRef, useState } from 'react';
import BillTable from '../BillTable';
import { loadGeneratedRows } from '../../lib/generated-rows';

// Astro supplies the populated static table through its HTML slot. Only the
// URL/options are serialized as island props, preserving the 100-row initial view.
export default function BulkBillTable({ children, url, displayLimit, suppressCount, totalCount }) {
  const [bills, setBills] = useState(null), [error, setError] = useState(false), [attempt, setAttempt] = useState(0);
  const container = useRef(null), pendingClick = useRef(null);
  const selector = 'button, a[href="#"]';
  useEffect(() => {
    let active = true;
    setError(false);
    loadGeneratedRows(url, 'bills', totalCount).then(rows => {
      if (active) setBills(rows);
    }).catch(() => { if (active) setError(true); });
    return () => { active = false; };
  }, [url, totalCount, attempt]);
  useEffect(() => {
    if (bills && pendingClick.current !== null) {
      const target = container.current.querySelectorAll(selector)[pendingClick.current];
      pendingClick.current = null;
      target?.click();
    }
  }, [bills]);
  const capture = event => {
    if (bills) return;
    const target = event.target.closest(selector);
    if (!target || target.closest('[role="alert"]')) return;
    event.preventDefault();
    pendingClick.current = [...container.current.querySelectorAll(selector)].indexOf(target);
  };
  return <div ref={container} data-bills-url={url} data-table-ready={bills ? 'true' : 'false'} onClickCapture={capture} aria-busy={!bills && !error}>
    {bills ? <BillTable bills={bills} displayLimit={displayLimit} suppressCount={suppressCount} /> : children}
    {error && <div role="alert">Could not load the bill list. <button onClick={() => setAttempt(value => value + 1)}>Try again</button></div>}
  </div>;
}
