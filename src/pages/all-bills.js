import React from "react";
import Link from "../components/InternalLink";
import { css } from "@emotion/react";
import Layout from '../design/Layout';
import BillTable from "../components/BillTable";
import ContactUs from "../components/ContactUs";
import NewsletterSignup from "../components/NewsletterSignup";
import { capitalize, numberFormat } from "../config/utils";
import { compactBillTableRow, getBills, withShellData } from "../lib/server-data";
import TruncatedContainer from "../components/TruncatedContainer";

const types = [
  "budget bill",
  "house bill",
  "senate bill",
  "constitutional amendment",
  "revenue resolution",
  "study resolution",
  "house resolution",
  "senate resolution",
  "joint resolution",
];

const allBillsPageStyle = css`
  h2 .top-link {
    font-size: 0.7em;
    font-weight: normal;
    font-style: italic;
  }
`;

// billsByType and totalCount come from getStaticProps — bills.json is excluded
// from the client JS bundle because it is only referenced inside getStaticProps.
const AllBills = ({ billsByType, totalCount }) => {
  return (
    <div css={allBillsPageStyle}>
      <Layout
        relativePath='/all-bills'
        pageTitle={"All Introduced Bills | 2025 MTFP Capitol Tracker"}
        pageDescription={"The lawmakers, bills and votes making Montana's laws at the 2025 Legislature."}
        socialTitle={"All Introduced Bills | 2025 MTFP Capitol Tracker"}
        socialDescription={"The lawmakers, bills and votes making Montana's laws at the 2025 Legislature."}
      >
        <h1>All 2025 bills</h1>
        <div className="note">
          <strong>{numberFormat(totalCount)}</strong> total bills, resolutions, and other measures introduced
        </div>
        <div>
          {billsByType.map((group, i) => (
            <span key={group.type}>
              {i !== 0 ? " • " : ""}
              <Link href={`/all-bills#${group.type.replace(" ", "-")}`} prefetch={false}>
                {capitalize(group.type)}s ({group.bills.length})
              </Link>
            </span>
          ))}
        </div>

        {billsByType.map((group, i) => (
          <div id={group.type.replace(" ", "-")} key={group.type}>
            <h2>
              {capitalize(group.type)}s ({group.bills.length}){" "}
              {i !== 0 && <Link className="top-link" href="/all-bills" prefetch={false}>&raquo; top of page</Link>}
            </h2>
            <BillTable bills={group.bills} displayLimit={100} />
            {i === 0 && <NewsletterSignup />}
          </div>
        ))}

        <ContactUs />
      </Layout>
    </div>
  );
};

export async function getStaticProps() {
  const billsJson = getBills();
  // Group bills by type at build time — avoids bundling bills.json into the client JS
  const billsByType = types.map(type => ({
    type,
    bills: billsJson.filter(d => d.type === type).map(compactBillTableRow),
  }));

  return {
    props: withShellData({
      billsByType,
      totalCount: billsJson.length,
    }),
  };
}

// head component for SEO
import Head from "next/head";

export const SeoHead = () => (
  <Head>
    <title>All 2025 bills</title>
    <meta name="description" content="Page for all 2025 bills" />
  </Head>
);

export default AllBills;
