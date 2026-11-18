import { sessionYear } from '../config/session';
import React from 'react';
import { css } from '@emotion/react';
import Link from '../components/InternalLink';
import ReactMarkdown from 'react-markdown';

import Layout from '../design/Layout';
import TruncatedContainer from '../components/TruncatedContainer';
import Roster from '../components/Roster';
import ChamberLeadership from '../components/ChamberLeadership';
import CommitteeSummary from '../components/committee/Summary';
import ContactUs from '../components/ContactUs';
import NewsletterSignup from '../components/NewsletterSignup';
import { getCommittees, getLawmakers, getSenate, lawmakerRosterRow, withShellData } from '../lib/server-data';

const committeeItemStyle = css`
  border: 1px solid var(--tan5);
  border-left: 4px solid var(--tan5);
  background: var(--tan1);
  padding: 0.2em;
  margin-bottom: 0.5em;

  h4 {
    padding: 0.2em;
    margin: 0.2em 0;
    a {
      text-transform: uppercase;
    }
  }
`;

// Page Component
const Senate = ({ senators, committees, senateData }) => {
  const { text, leadership } = senateData

  return (
    <Layout
      relativePath='/senate'
      pageTitle={`Montana Senate | ${sessionYear} MTFP Capitol Tracker`}
      pageDescription={`The lawmakers of the ${sessionYear} Montana Senate.`}
      socialTitle={`Montana Senate | ${sessionYear} MTFP Capitol Tracker`}
      socialDescription={`The lawmakers of the ${sessionYear} Montana Senate.`}
    >
      
      <h1>The Montana Senate</h1>
      <Link href="/senate#members" prefetch={false}>Senators ({senators.length})</Link> • <Link href="/senate#committees" prefetch={false}>Committees ({committees.length})</Link>
      <ReactMarkdown>{text}</ReactMarkdown>

      <h3>Leadership</h3>
      <ChamberLeadership leadership={leadership} />

      <h3 id="members">Membership</h3>
      <TruncatedContainer height={600} closedText="See full roster" openedText="See less" defaultOpen={true}>
        <Roster chamberLabel="Senate" lawmakers={senators} />
      </TruncatedContainer>

      <NewsletterSignup />

      <h3 id="committees">Senate Committees</h3>
      {committees.map((committee) => {
        const { name, key, members, ...committeeProps } = committee;
        return (
          <div key={key} css={committeeItemStyle}>
            <h4>
              👥 <Link href={`/committees/${key}/`} prefetch={false}>{name}</Link> • {members.length} members
            </h4>
            <CommitteeSummary
              {...committeeProps}
              committeeKey={key}
              name={name}
              members={members}
              billCount={committee.bills.length}
            />
          </div>
        );
      })}

      <ContactUs />
    </Layout>
  );
};

export default Senate;

export const getStaticProps = async () => {
    const lawmakers = getLawmakers();
    const committeesData = getCommittees();
    const senateData = getSenate();
    const senators = lawmakers
      .filter(lawmaker => lawmaker.chamber === 'senate' && lawmaker.isActive)
      .map(lawmakerRosterRow);
    
    const committees = committeesData.filter(committee => committee.chamber === 'senate');

  return {
    props: withShellData({
      senators,
      committees,
      senateData,
    }),
  };
};
