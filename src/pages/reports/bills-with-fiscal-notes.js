import React from 'react';
import Layout from '../../design/Layout';
import BillTable from '../../components/BillTable';
import ContactUs from '../../components/ContactUs';
import { compactBillTableRow, getBills, withShellData } from '../../lib/server-data';

const FiscalNoteBills = ({ bills }) => {
  return (
    <div>
      <Layout>
        <h1>2025 bills with fiscal notes</h1>
        <BillTable bills={bills} displayLimit={1200} />
        <ContactUs />
      </Layout>
    </div>
  );
};

export const getStaticProps = async () => {
  const bills = getBills();
  // Filter bills with fiscal notes
  const billsWithFiscalNotes = bills
    .filter(bill => bill.fiscalNoteUrl !== null)
    .map(compactBillTableRow);

  return {
    props: withShellData({
      bills: billsWithFiscalNotes,
    }),
  };
};

export default FiscalNoteBills;
