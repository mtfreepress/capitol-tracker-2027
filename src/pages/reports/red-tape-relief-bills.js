import React, { useMemo } from "react";
import Layout from '../../design/Layout';
import BillTable, { expandBillRow } from '../../components/BillTable';
import ContactUs from '../../components/ContactUs';
import { percentFormat } from '../../config/utils';
import { compactBillTableRow, getBills, withShellData } from '../../lib/server-data';

const COMPACT_PROGRESS_STEPS = ['first committee', 'first chamber', 'second chamber', 'reconciliation', 'governor'];

const progressStatus = (bill, stepName) => {
  if (Array.isArray(bill.progress) && bill.progress.length === COMPACT_PROGRESS_STEPS.length && bill.progress.every(item => item === null || typeof item === 'string')) {
    return bill.progress[COMPACT_PROGRESS_STEPS.indexOf(stepName)];
  }
  return bill.progress.find(d => d.step === stepName)?.status;
};

const RedTapeBills = ({ bills }) => {
  const billRows = useMemo(() => bills.map(expandBillRow), [bills]);
  const pastFirstCommittee = billRows.filter(bill => progressStatus(bill, 'first committee') === 'passed');
  const pastFirstChamber = billRows.filter(bill => progressStatus(bill, 'first chamber') === 'passed');
  const pastSecondChamber = billRows.filter(bill => progressStatus(bill, 'second chamber') === 'passed');
  const signed = billRows.filter(bill => progressStatus(bill, 'governor') === 'passed');

  return (
    <div>
      <Layout>
        <h1>Red Tape Relief Bills</h1>
        <ul>
          <li>Introduced: {billRows.length}</li>
          <li>Past first committee: <strong>{pastFirstCommittee.length}</strong> ({percentFormat(pastFirstCommittee.length / billRows.length)})</li>
          <li>Past first chamber: <strong>{pastFirstChamber.length}</strong> ({percentFormat(pastFirstChamber.length / billRows.length)})</li>
          <li>Past second chamber: <strong>{pastSecondChamber.length}</strong> ({percentFormat(pastSecondChamber.length / billRows.length)})</li>
          <li>Signed by governor: <strong>{signed.length}</strong> ({percentFormat(signed.length / billRows.length)})</li>
        </ul>
        <BillTable bills={billRows} displayLimit={1200} />
        <ContactUs />
      </Layout>
    </div>
  );
};

export async function getStaticProps() {
  const bills = getBills()
    .filter(bill => bill.tags.includes("Red Tape Relief bills"))
    .sort((a, b) => +a.identifier.slice(2,) - +b.identifier.slice(2,));

  return {
    props: withShellData({
      bills: bills.map(compactBillTableRow),
    }),
  };
}

export default RedTapeBills;
