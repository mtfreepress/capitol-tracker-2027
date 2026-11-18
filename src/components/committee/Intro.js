import React from 'react';
import { css } from '@emotion/react';
import ReactMarkdown from 'react-markdown';
import CommitteeSummary from './Summary';
import { lawmakerUrl } from '../../config/utils';
import { partyColors } from '../../config/config';

const committeeMemberListStyle = css`
  display: flex;
  flex-wrap: wrap;
  margin-left: -0.5em;

  .col {
    flex: 1 0 250px;
    margin: 0.5em;
  }

  .item {
    border: 1px solid var(--tan2);
    background: var(--tan1);
    padding: 0.2em 0.5em;
    margin: 0;
    margin-bottom: 0.2em;
  }
  
  .header {
    font-weight: bold;
    margin-bottom: 0.5em;
  }
`;

export default function CommitteeIntro({ committee }) {
    const basePath = process.env.BASE_PATH || '';
    const { key, name, members, committeePageText } = committee;
    const chair = members && members.find(d => d.role && d.role.toLowerCase() === 'chair');

    const sortByRole = (a, b) => {
        // role hierarchy
        const roleRank = {
            'chair': 1,
            'vice chair': 2,
            'vice-chair': 2, // just in case there is a weird hyphen
            'member': 3
        };

        // role ranks (defaulting to member if role is undefined)
        const rankA = roleRank[(a.role || '').toLowerCase()] || 99;
        const rankB = roleRank[(b.role || '').toLowerCase()] || 99;

        // sort by role rank
        return rankA - rankB;
    };

    // split into members of each party
    const republicanMembers = members ?
        members.filter(m => m.party === 'R').sort(sortByRole) :
        [];

    const democratMembers = members ?
        members.filter(m => m.party === 'D').sort(sortByRole) :
        [];

    return <>
            <h1>{name} Committee</h1>
            <CommitteeSummary {...committee} committeeKey={key} />

            {chair && (
                <div style={{ fontSize: '1.2em', margin: '0.5em 0' }}>
                    🪑 Chair:
                    <a href={`${basePath}/lawmakers/${lawmakerUrl(chair.name)}`}>
                        <strong> {chair.name}</strong>
                        <span style={{ color: partyColors(chair.party) }}>
                            {' '}({chair.party}-{chair.locale})
                        </span>
                    </a>
                </div>
            )}

            {committeePageText && <ReactMarkdown>{committeePageText}</ReactMarkdown>}

            <hr />

            <h2>Members ({members ? members.length : 0})</h2>
            <div css={committeeMemberListStyle}>
                <div className="col">
                    <div className="header"><strong>{republicanMembers.length}</strong> Republicans</div>
                    {republicanMembers.map(m => (
                        <div className="item" key={m.name} style={{ borderLeft: `5px solid ${partyColors(m.party)}` }}>
                            👤{' '}
                            <a href={`${basePath}/lawmakers/${lawmakerUrl(m.name)}`}>
                                <strong>{m.name}</strong>{' '}
                                <span style={{ color: partyColors(m.party) }}>({m.party}-{m.locale})</span>
                            </a>
                            {m.role && m.role.toLowerCase() !== 'member' && <span> – {m.role}</span>}
                        </div>
                    ))}
                </div>
                <div className="col">
                    <div className="header"><strong>{democratMembers.length}</strong> Democrats</div>
                    {democratMembers.map(m => (
                        <div className="item" key={m.name} style={{ borderLeft: `5px solid ${partyColors(m.party)}` }}>
                            👤{' '}
                            <a href={`${basePath}/lawmakers/${lawmakerUrl(m.name)}`}>
                                <strong>{m.name}</strong>{' '}
                                <span style={{ color: partyColors(m.party) }}>({m.party}-{m.locale})</span>
                            </a>
                            {m.role && m.role.toLowerCase() !== 'member' && <span> – {m.role}</span>}
                        </div>
                    ))}
                </div>
            </div>

            <hr />

    </>;
}
