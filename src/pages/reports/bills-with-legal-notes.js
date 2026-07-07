import React from "react";
import Layout from '../../design/Layout';
import BillTable from '../../components/BillTable';
import ContactUs from '../../components/ContactUs';
import { compactBillTableRow, getBills, withShellData } from '../../lib/server-data';

const LegalNoteBills = ({ billsWithLegalNotes }) => {
  return (
    <div>
      <Layout>
        <h1>2023 bills with legal notes</h1>
        <BillTable bills={billsWithLegalNotes} displayLimit={1200} />
        <ContactUs />
      </Layout>
    </div>
  );
};

// Function to fetch bills with legal notes
export const getStaticProps = async () => {
  const bills = getBills();
  // Filter bills to include only those with legal notes
  const billsWithLegalNotes = bills
    .filter(bill => bill.legalNoteUrl !== null)
    .map(compactBillTableRow);

  return {
    props: withShellData({
      billsWithLegalNotes,
    }),
  };
};

export default LegalNoteBills;
