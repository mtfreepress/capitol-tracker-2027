import { sessionYear } from '../config/session';
import React, { useMemo } from 'react';
import ReactMarkdown from 'react-markdown';
import Head from 'next/head'; // For SEO
import Layout from '../design/Layout';
import LinksList from '../components/LinksList';
import ContactUs from '../components/ContactUs';
import BillTable, { expandBillRow } from '../components/BillTable';
import NewsletterSignup from '../components/NewsletterSignup';

import { numberFormat, dateFormat } from '../config/utils';
import { compactBillTableRow, getBills, getGovernor, withShellData } from '../lib/server-data';

const plural = (value) => (value !== 1 ? 's' : '');
const governorStatusLabel = bill => (
  bill.governorStatusLabel
  || bill.progress?.find?.(d => d.step === 'governor')?.statusLabel
);

const Governor = ({ billsTransmittedToGovernor, passedBothChambersNotSent, governorData }) => {
  const { text, articles } = governorData;
  const transmittedToGovernor = useMemo(
    () => billsTransmittedToGovernor.map(expandBillRow),
    [billsTransmittedToGovernor],
  );
  const passedButNotSent = useMemo(
    () => passedBothChambersNotSent.map(expandBillRow),
    [passedBothChambersNotSent],
  );
  const allGovernorBills = [...transmittedToGovernor, ...passedButNotSent];

  // Awaiting action only from transmitted bills
  const awaitingActionBills = transmittedToGovernor.filter(b => {
    return governorStatusLabel(b) === 'Pending';
  });

  // Special lists from allGovernorBills
  const vetoedBills = allGovernorBills.filter(b => {
    return governorStatusLabel(b) === 'Vetoed';
  });

  const signedBills = allGovernorBills.filter(b => {
    return governorStatusLabel(b) === 'Signed';
  });

  const amendmentSuggestedBills = allGovernorBills.filter(b => {
    return governorStatusLabel(b) === 'Amendment suggested';
  });

  const vetoOverrideAttempts = allGovernorBills.filter(b => {
    return governorStatusLabel(b) === 'Veto Override Pending';
  });

  const successfulVetoOverrides = allGovernorBills.filter(b => {
    return governorStatusLabel(b) === 'Veto Overridden';
  });

  const letBecomeLawBills = allGovernorBills.filter(b => {
    return governorStatusLabel(b) === 'Became law unsigned';
  });

  const becameLawWithLineItemVetoBills = allGovernorBills.filter(b => {
    return governorStatusLabel(b) === 'Became law with line-item vetoes';
  });

  // list of bills that are vetoed or signed from the passedBothChambersNotSent list to remove
  const excludeIds = new Set([
    ...vetoedBills.map(b => b.identifier),
    ...signedBills.map(b => b.identifier),

    // just in case™ we have this issue with other action types in the future
    // ...amendmentSuggestedBills.map(b => b.identifier),
    // ...vetoOverrideAttempts.map(b => b.identifier),
    // ...successfulVetoOverrides.map(b => b.identifier),
    // ...letBecomeLawBills.map(b => b.identifier),
    // ...becameLawWithLineItemVetoBills.map(b => b.identifier),
  ]);

  // Filter out bills that have been vetoed or signed from the passedBothChambersNotSent list
  const cleanPassedBothChambersNotSent = passedButNotSent.filter(
    b => !excludeIds.has(b.identifier)
  );

  return (
    <div>
      <Layout
        relativePath='/governor'
        pageTitle={`Gov. Greg Gianforte | ${sessionYear} MTFP Capitol Tracker`}
        pageDescription={`Montana Gov. Greg Gianforte's ${sessionYear} bill signatures and vetoes.`}
        socialTitle={`Gov. Greg Gianforte | ${sessionYear} MTFP Capitol Tracker`}
        socialDescription={`Montana Gov. Greg Gianforte's ${sessionYear} bill signatures and vetoes..`}
      >

        <h1>Gov. Greg Gianforte</h1>
        <ReactMarkdown>{text}</ReactMarkdown>

        <div>
          <strong style={{ fontSize: '1.8em' }}>{numberFormat(transmittedToGovernor.length)}</strong> {sessionYear} bill{plural(transmittedToGovernor.length)} have been transmitted to Gov. Gianforte for his signature.
        </div>

        <div>
          Another <strong style={{ fontSize: '1.8em' }}>{numberFormat(cleanPassedBothChambersNotSent.length)}</strong> bills have been passed by both chambers of the Legislature but haven{"\u0027"}t yet been transmitted to the governor.
        </div>

        <h4>Awaiting action ({numberFormat(awaitingActionBills.length)})</h4>
        <BillTable bills={awaitingActionBills} displayLimit={5} />

        <h4>Vetoed ({numberFormat(vetoedBills.length)})</h4>
        <div className="note">
          Vetos can be overridden by two-thirds majorities in the House and Senate.
        </div>
        <BillTable bills={vetoedBills} displayLimit={5} />

        {vetoOverrideAttempts.length > 0 && (
          <>
            <h4>Pending veto override efforts ({numberFormat(vetoOverrideAttempts.length)})</h4>
            <BillTable bills={vetoOverrideAttempts} displayLimit={5} />
          </>
        )}

        {amendmentSuggestedBills.length > 0 && (
          <>
            <h4>Returned with suggested amendment ({numberFormat(amendmentSuggestedBills.length)})</h4>
            <BillTable bills={amendmentSuggestedBills} displayLimit={5} />
          </>
        )}

        {successfulVetoOverrides.length > 0 && (
          <>
            <h4>Vetoes overridden by Legislature ({numberFormat(successfulVetoOverrides.length)})</h4>
            <BillTable bills={successfulVetoOverrides} displayLimit={5} />
          </>
        )}

        {becameLawWithLineItemVetoBills.length > 0 && (
          <>
            <h4>Became law with line-item vetoes ({numberFormat(becameLawWithLineItemVetoBills.length)})</h4>
            <div className="note">
              These bills became law after the session ended, with the Governor&#39;s line-item vetoes taking effect automatically.
            </div>
            <BillTable bills={becameLawWithLineItemVetoBills} displayLimit={5} />
          </>
        )}

        <h4>Signed into law ({numberFormat(signedBills.length)})</h4>
        <BillTable bills={signedBills} displayLimit={5} />

        {cleanPassedBothChambersNotSent.length > 0 && (
          <>
            <h4>Passed the Legislature but not yet sent to governor ({numberFormat(cleanPassedBothChambersNotSent.length)})</h4>
            <BillTable bills={cleanPassedBothChambersNotSent} displayLimit={5} />
          </>
        )}

        <h4>Became law without signature</h4>
        <div className="note">
          Bills that have become law without the governor&#39;s signature after the governor chooses not to issue a signature or a veto by the 10-day deadline specified in the Montana Constitution.
        </div>
        <BillTable bills={letBecomeLawBills} displayLimit={5} />

        <NewsletterSignup />

        <h3>Montana Free Press coverage</h3>
        <div>{sessionYear} legislative stories involving the Governor&#39;s Office.</div>
        <LinksList articles={articles} />

        <ContactUs />
      </Layout>
    </div>
  );
};

// Fetch data at build time
export async function getStaticProps() {
  const bills = getBills();
  const governorData = getGovernor();

  // Filter to include only House Bills and Senate Bills — No resolutions
  const regularBills = bills.filter(bill => {
    return bill.type === 'house bill' || bill.type === 'senate bill' || bill.type === 'budget bill';
  });

  // Apply the transmitted to governor filter to only HB and SB bills
  const billsTransmittedToGovernor = regularBills.filter(bill => bill.hasBeenSentToGovernor);

  // Filter bills that passed both chambers but not yet sent to governor
  // Also only include HB and SB bills (not resolutions)
  const passedBothChambersNotSent = regularBills.filter(bill => {
    // Check if the bill passed first chamber
    const firstChamberProgress = bill.progress.find(d => d.step === 'first chamber');
    const passedFirstChamber = firstChamberProgress && firstChamberProgress.status === 'passed';

    // Check if the bill passed second chamber
    const secondChamberProgress = bill.progress.find(d => d.step === 'second chamber');
    const passedSecondChamber = secondChamberProgress && secondChamberProgress.status === 'passed';

    // Check if reconciliation was needed and completed (if applicable)
    const reconciliationProgress = bill.progress.find(d => d.step === 'reconciliation');
    const reconciliationComplete = !reconciliationProgress ||
      reconciliationProgress.status === 'passed' ||
      reconciliationProgress.status === 'skipped';

    // Not yet sent to governor
    const notSentToGovernor = !bill.hasBeenSentToGovernor;

    return passedFirstChamber && passedSecondChamber && reconciliationComplete && notSentToGovernor;
  });

  return {
    props: withShellData({
      billsTransmittedToGovernor: billsTransmittedToGovernor.map(bill =>
        compactBillTableRow(bill, { includeGovernorStatusLabel: true }),
      ),
      passedBothChambersNotSent: passedBothChambersNotSent.map(bill =>
        compactBillTableRow(bill, { includeGovernorStatusLabel: true }),
      ),
      governorData,
    }),
  };
}

export default Governor;
