import React from "react";
import Layout from '../../design/Layout';
import BillTable from '../../components/BillTable';
import ContactUs from '../../components/ContactUs';
import { percentFormat } from '../../config/utils';
import { billTableRow, getBills, withShellData } from '../../lib/server-data';

const COMPACT_PROGRESS_STEPS = ['first committee', 'first chamber', 'second chamber', 'reconciliation', 'governor'];

const progressStatus = (bill, stepName) => {
  if (Array.isArray(bill.progress) && bill.progress.length === COMPACT_PROGRESS_STEPS.length && bill.progress.every(item => item === null || typeof item === 'string')) {
    return bill.progress[COMPACT_PROGRESS_STEPS.indexOf(stepName)];
  }
  return bill.progress.find(d => d.step === stepName)?.status;
};

const RedTapeBills = ({ bills }) => {
  const pastFirstCommittee = bills.filter(bill => progressStatus(bill, 'first committee') === 'passed');
  const pastFirstChamber = bills.filter(bill => progressStatus(bill, 'first chamber') === 'passed');
  const pastSecondChamber = bills.filter(bill => progressStatus(bill, 'second chamber') === 'passed');
  const signed = bills.filter(bill => progressStatus(bill, 'governor') === 'passed');

  return (
    <div>
      <Layout>
        <h1>Red Tape Relief Bills</h1>
        <ul>
          <li>Introduced: {bills.length}</li>
          <li>Past first committee: <strong>{pastFirstCommittee.length}</strong> ({percentFormat(pastFirstCommittee.length / bills.length)})</li>
          <li>Past first chamber: <strong>{pastFirstChamber.length}</strong> ({percentFormat(pastFirstChamber.length / bills.length)})</li>
          <li>Past second chamber: <strong>{pastSecondChamber.length}</strong> ({percentFormat(pastSecondChamber.length / bills.length)})</li>
          <li>Signed by governor: <strong>{signed.length}</strong> ({percentFormat(signed.length / bills.length)})</li>
        </ul>
        <BillTable bills={bills} displayLimit={1200} />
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
      bills: bills.map(billTableRow),
    }),
  };
}

export default RedTapeBills;
