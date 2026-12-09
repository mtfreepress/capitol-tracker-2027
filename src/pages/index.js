import { sessionYear } from '../config/session';
import React from "react";
import Layout from '../design/Layout';
import BillTable from '../components/BillTable';
import InfoPopup from '../components/InfoPopup';
import NewsletterSignup from '../components/NewsletterSignup';
import ContactUs from '../components/ContactUs';
import BillLookup from '../components/input/BillLookup';
import LawmakerLookup from '../components/input/LawmakerLookup';
import DistrictLookup from '../components/input/DistrictLookup';
import { urlize } from '../config/utils';
import { billTableRow, getBillCategories, getBills, getLawmakers, getProcessAnnotations, withShellData } from '../lib/server-data';

const Index = ({ keyBills, billIndex, lawmakerIndex, keyBillCategories, processAnnotations }) => {
  const howBillsMoveObj = processAnnotations.find(item => item.key === "howBillsMove");
  const howBillsMove = howBillsMoveObj ? howBillsMoveObj.content : null;

  return (
    <div>
      <Layout home
          relativePath='/'
          pageTitle={`${sessionYear} Montana Capitol Tracker | Montana Free Press`}
          pageDescription={`The lawmakers, bills and votes making Montana's laws at the ${sessionYear} Legislature.`}
          socialTitle={`${sessionYear} Montana Free Press Capitol Tracker`}
          socialDescription={`The lawmakers, bills and votes making Montana's laws at the ${sessionYear} Legislature.`}
        >
        {/* TODO: Rework "Key Bills" */}
        {/* <h2 id="key-bill-status">Key bill progress</h2>
        <div>
          {keyBillCategories.sort((a, b) => a.order - b.order).map((c, i) => (
            <span key={c.category}>
              {i !== 0 ? ' • ' : ''}
              <Link href={`/#${urlize(c.category)}`}>{c.category}</Link>
            </span>
          ))}
        </div>
        <div className="note">
          Major legislation identified by MTFP reporters. Where ambiguous, official bill titles are annotated with plain language summaries.
        </div> */}
        <InfoPopup label="How bills move through the Legislature" content={howBillsMove} />
        {
          keyBillCategories
            .filter(d => d.show)
            .sort((a, b) => a.order - b.order)
            .map(c => {
              const billsInCat = keyBills.filter(d => d.majorBillCategory === c.category);
              return (
                <div key={c.category} id={urlize(c.category)}>
                  <h4>{c.category}</h4>
                  <div className="note">{c.description}</div>
                  <BillTable bills={billsInCat} displayLimit={15} suppressCount={true} />
                </div>
              );
            })
        }
        <h2 id="find-bill">Find a bill</h2>
        <BillLookup bills={billIndex} />
        <h2 id="find-lawmaker">Find a lawmaker</h2>
        <LawmakerLookup lawmakers={lawmakerIndex} />
        <NewsletterSignup />
        <h2 id="find-district">Find your district</h2>
        <DistrictLookup lawmakers={lawmakerIndex} />
        <ContactUs />
      </Layout>
    </div>
  );
};

export async function getStaticProps() {
  const bills = getBills();
  const lawmakers = getLawmakers();
  const keyBillCategories = getBillCategories();
  const processAnnotations = getProcessAnnotations();
  const keyBills = bills
    .filter(bill => bill.isMajorBill)
    .map(bill => ({
      ...billTableRow(bill),
      majorBillCategory: bill.majorBillCategory,
    }));
  // Trim to only fields used by BillLookup (key, identifier, title)
  const billIndex = bills.map(({ key, identifier, title }) => [key, identifier, title]);
  // Trim to only fields used by LawmakerLookup and DistrictLookup
  const lawmakerIndex = lawmakers.map(({ key, title, name, party, district, locale, phone, email, isActive }) => [
    key,
    title,
    name,
    party,
    district,
    locale,
    phone,
    email,
    isActive ? 1 : 0,
  ]);

  return {
    props: withShellData({
      keyBills,
      billIndex,
      lawmakerIndex,
      keyBillCategories,
      processAnnotations,
    }),
  };
}

export default Index;
