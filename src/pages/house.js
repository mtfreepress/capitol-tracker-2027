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
import { getCommittees, getHouse, getLawmakers, lawmakerRosterRow, withShellData } from '../lib/server-data';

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
const House = ({ representatives, committees, houseData }) => {
  const { text, leadership } = houseData

  return (
    <Layout
      relativePath='/house'
      pageTitle={`Montana House | ${sessionYear} MTFP Capitol Tracker`}
      pageDescription={`The lawmakers of the ${sessionYear} Montana House.`}
      socialTitle={`Montana House | ${sessionYear} MTFP Capitol Tracker`}
      socialDescription={`The lawmakers of the ${sessionYear} Montana House.`}
    >
      
      <h1>The Montana House</h1>
      <Link href="/house#members" prefetch={false}>Representatives ({representatives.length})</Link> • <Link href="/house#committees" prefetch={false}>Committees ({committees.length})</Link>
      <ReactMarkdown>{text}</ReactMarkdown>

      <h3>Leadership</h3>
      <ChamberLeadership leadership={leadership} />

      <h3 id="members">Membership</h3>
      <TruncatedContainer height={600} closedText="See full roster" openedText="See less" defaultOpen={true}>
        <Roster chamberLabel="House" lawmakers={representatives} />
      </TruncatedContainer>

      <NewsletterSignup />

      <h3 id="committees">House Committees</h3>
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

export default House;

export const getStaticProps = async () => {
    const lawmakers = getLawmakers();
    const committeesData = getCommittees();
    const houseData = getHouse();
    const representatives = lawmakers
      .filter(lawmaker => lawmaker.chamber === 'house' && lawmaker.isActive)
      .map(lawmakerRosterRow);
    
    const committees = committeesData.filter(committee => committee.chamber === 'house');

  return {
    props: withShellData({
      representatives,
      committees,
      houseData,
    }),
  };
};
