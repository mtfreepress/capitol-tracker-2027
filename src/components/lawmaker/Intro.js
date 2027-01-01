import React from 'react';
import { css } from '@emotion/react';
import ReactMarkdown from 'react-markdown';
import MarkdownLink from '../common/MarkdownLink';
import LawmakerPortrait from './Portrait';
import LawmakerCommittees from './Committees';
import LinksList from '../LinksList';
import { sessionYear } from '../../config/session';
import { listToText, cleanPhoneString, sessionOrdinal } from '../../config/utils';
import { partyColors } from '../../config/config';

const topperBar = css`
  display: flex;
  flex-wrap: wrap;
  border: 1px solid #806F47;
  background-color: #eae3da;
  padding: 0.5em;
`;

const portraitColCss = css`
  margin-right: 1em;
`;

const infoCol = css`
  flex: 1 0 100px;
  h1 {
    font-size: 1.5em;
    margin-top: 0;
    margin-bottom: 0.1em;
  }
`;

const contactLineCss = css`
  font-size: 0.9em;
  margin-top: 0.4em;
  a {
    display: block;
    width: fit-content;
    max-width: 100%;
    overflow-wrap: anywhere;
    padding: 0.25em 0;
  }
`;

const anchorLinksBoxStyle = css`
  color: var(--tan4);
  padding: 0.5em 0;
`;

const getPartyLabel = (key) => {
  return {
    'R': 'Republican',
    'D': 'Democrat',
  }[key];
};

export default function LawmakerIntro({ lawmaker }) {
  const { key, title, name, lastName, party, district, locale, districtLocale, committees, legislativeHistory, leadershipTitle, articles, phone, email, lawmakerPageText, portrait } = lawmaker;
  return <>
      <div css={topperBar}>
        <div css={portraitColCss} style={{ borderTop: `6px solid ${partyColors(party)}` }}>
          <LawmakerPortrait image={portrait} alt={`${title} ${name}, ${district}`} />
        </div>
        <div css={infoCol}>
          <h1>{`${title} ${name}`}</h1>
          <div>{`${sessionOrdinal(legislativeHistory)}-session ${getPartyLabel(party)}`}{locale && ` from ${locale}`}</div>
          {leadershipTitle && <div>{leadershipTitle}</div>}
          <div>{`Representing ${district.replace('SD', 'Senate District').replace('HD', 'House District')}`}</div>
          <div>{districtLocale}</div>
          <div css={contactLineCss}>
            {email && <a href={`mailto:${email}`}>{email}</a>}
            {phone && <a href={`tel:${cleanPhoneString(phone)}`}>{phone}</a>}
          </div>
        </div>
      </div>

      <div css={anchorLinksBoxStyle}>
        <a href="#committees">Committees</a> •
        <a href="#bills-sponsored">Bills</a> •
        <a href="#floor-statistics">Voting stats</a> •
        <a href="#election-history">2026 election margin</a> •
        {articles.length > 0 && <a href="#mtfp-coverage">MTFP Coverage</a>}
      </div>

      {/* Display both the custom text and the history component when lawmakerPageText exists */}
      {lawmakerPageText ? (
        <>
          <ReactMarkdown components={{ a: MarkdownLink }}>{lawmakerPageText}</ReactMarkdown>
          <History name={lastName} history={legislativeHistory} />
        </>
      ) : (
        <History name={lastName} history={legislativeHistory} />
      )}

      <h3 id="mtfp-coverage">Montana Free Press coverage</h3>
      {articles.length > 0 ? <LinksList articles={articles} /> : <div>Nothing currently tagged in our archive.</div>}

      <h3 id="committees">Committee assignments</h3>

      <LawmakerCommittees committees={committees} />

  </>;
}

const History = ({ name, history }) => {
  const pastSessions = history.filter((d) => String(d.year) !== String(sessionYear));
  const pastHouseSessions = pastSessions.filter((d) => d.chamber === 'house');
  const pastSenateSessions = pastSessions.filter((d) => d.chamber === 'senate');

  if (!pastSessions.length) {
    return <p>{`${sessionYear} is the first session ${name} has served in the Legislature.`}</p>;
  } else if (!pastSenateSessions.length) {
    return <p>{`${name} previously served in the Montana House in ${listToText(pastHouseSessions.map((d) => d.year))}.`}</p>;
  } else if (!pastHouseSessions.length) {
    return <p>{`${name} previously served in the Montana Senate in ${listToText(pastSenateSessions.map((d) => d.year))}.`}</p>;
  } else {
    return (
      <p>
        {`${name} previously served in the Montana Senate in ${listToText(pastSenateSessions.map((d) => d.year))}, as well as the House in ${listToText(
          pastHouseSessions.map((d) => d.year)
        )}.`}
      </p>
    );
  }
};

