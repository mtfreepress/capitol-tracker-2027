import React from 'react';
import Layout from '../../design/Layout';
import BillTable from '../../components/BillTable';
import ContactUs from '../../components/ContactUs';
import { compactBillTableRow, getBills, withShellData } from '../../lib/server-data';

const BillsWithAmendments = ({ bills }) => {
  return (
    <div>
      <Layout>
        <h1>2023 bills with proposed amendments</h1>
        <BillTable bills={bills} displayLimit={1200} />
        <ContactUs />
      </Layout>
    </div>
  );
};

export const getStaticProps = async () => {
  const bills = getBills();
  // Filter bills with proposed amendments
  const billsWithAmendments = bills
    .filter(bill => bill.amendmentsUrl !== null)
    .map(compactBillTableRow);

  return {
    props: withShellData({
      bills: billsWithAmendments,
    }),
  };
};

export default BillsWithAmendments;
