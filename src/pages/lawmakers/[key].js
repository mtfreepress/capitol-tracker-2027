import { sessionYear } from '../../config/session';
import React from "react";

import Layout from '../../design/Layout';
import ContactUs from '../../components/ContactUs';
import NewsletterSignup from '../../components/NewsletterSignup';
import LawmakerIntro from '../../components/lawmaker/Intro';
import BillTable from '../../components/BillTable';

import LawmakerElectionHistory from '../../components/lawmaker/ElectionHistory';
import LawmakerVotingSummary from '../../components/lawmaker/VotingSummary';
import { fetchLawmakerPaths, fetchLawmakerData } from "../../lib/lawmaker";
import { fetchPortraitImage } from "../../lib/portrait";
import { withShellData } from "../../lib/server-data";


const LawmakerPage = ({ lawmaker }) => {
  const { key, title, name, party, locale, district, votingSummary, sponsoredBills } = lawmaker;

  return (
    <Layout
      relativePath={`/lawmakers/${key}`}
      // pageFeatureImage={`/images/portraits/${sessionYear}/${key}.jpg`} // TODO when we have time to troubleshoot
      // pageFeatureImageWidth // optional?
      // pageFeatureImageHeight // optional?
      pageTitle={`${title} ${name}, ${party}-${locale} | ${sessionYear} MTFP Capitol Tracker`}
      pageDescription={`Election history, sponsored bills, committee assignments and more for ${title} ${name}, ${party}-${locale}.`}
      socialTitle={`${title} ${name}, ${party}-${locale} | ${sessionYear} MTFP Capitol Tracker`}
      socialDescription={`Election history, sponsored bills, committee assignments and more for ${title} ${name}, ${party}-${locale}.`}
    >

      <LawmakerIntro lawmaker={lawmaker} />

      <h3 id="bills-sponsored">Bills sponsored</h3>
      <BillTable bills={sponsoredBills} />

      <NewsletterSignup />

      <h3 id="floor-statistics">Floor vote statistics</h3>
      <LawmakerVotingSummary lawmaker={lawmaker} votingSummary={votingSummary} />

      <h3 id="election-history">{`${district} election results`}</h3>
      <LawmakerElectionHistory lawmaker={lawmaker} />


      <ContactUs />
    </Layout>
  );
};

export default LawmakerPage;

// Fetch Data for Static Generation
export async function getStaticProps({ params }) {
  const lawmaker = await fetchLawmakerData(params.key);
  const portrait = await fetchPortraitImage(lawmaker.portrait);
  // console.log('Fetched portrait:', portrait); // Debug log
  return {
    props: withShellData({
      lawmaker: {
        ...lawmaker,
        portrait,
      },
    }),
  };
}


export async function getStaticPaths() {
  const paths = await fetchLawmakerPaths();
  return { paths, fallback: false };
}
