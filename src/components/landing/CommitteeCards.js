import React from 'react';
import { css } from '@emotion/react';
import Link from '../InternalLink';
import CommitteeSummary from '../committee/Summary';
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

export default function CommitteeCards({ committees }) {
  return <>{committees.map(committee => {
    const { name, key, members, ...props } = committee;
    return <div key={key} css={committeeItemStyle}>
      <h4>👥 <Link href={`/committees/${key}/`} prefetch={false}>{name}</Link> • {members.length} members</h4>
      <CommitteeSummary {...props} committeeKey={key} name={name} members={members} billCount={committee.bills.length} />
    </div>;
  })}</>;
}
