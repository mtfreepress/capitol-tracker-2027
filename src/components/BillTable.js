import React, { useState, useMemo } from 'react';
import { css } from '@emotion/react';
import Link from 'next/link';
import DocumentModal from './common/DocumentModal';
import BillTextLink from './common/BillTextLink';
import { fetchDocumentList } from '../config/utils';
import { billStatusSymbols, billProgressStepLabels, statusColors, partyColors } from '../config/config';
import { billUrl, lawmakerUrl } from '../config/utils';

const DEFAULT_DISPLAY_LIMIT = 10;
const DEFAULT_SORT = (a, b) => +a.identifier.substring(3) - +b.identifier.substring(3);
const COMPACT_PROGRESS_STEPS = ['first committee', 'first chamber', 'second chamber', 'reconciliation', 'governor'];
const BASE_PATH = process.env.BASE_PATH || '';

const publicPath = value => {
  if (!value || typeof value !== 'string') return value ?? null;
  if (/^[a-z][a-z0-9+.-]*:/i.test(value) || value.startsWith('//')) return value;
  if (!value.startsWith('/')) return value;
  if (!BASE_PATH || value.startsWith(`${BASE_PATH}/`)) return value;
  return `${BASE_PATH}${value}`;
};

export const expandBillRow = row => {
  if (!Array.isArray(row)) return row;
  return {
    key: row[0],
    title: row[1],
    identifier: row[2],
    chamber: row[3],
    status: row[4],
    explanation: row[5],
    hasBillText: Boolean(row[6]),
    textUrl: row[7],
    fiscalNoteUrl: row[8],
    legalNoteUrl: row[9],
    amendmentsUrl: row[10],
    vetoMemoUrl: row[11],
    vetoPollUrl: row[12],
    numArticles: row[13],
    sponsor: row[14] ? { name: row[14][0], party: row[14][1] } : null,
    progress: row[15],
    governorStatusLabel: row[16],
  };
};

const BillTable = ({ bills, suppressCount, sortFunction = DEFAULT_SORT, displayLimit = DEFAULT_DISPLAY_LIMIT }) => {
  const [isTruncated, setIsTruncated] = useState(true);

  const toggleDisplayLimit = () => {
    setIsTruncated(!isTruncated);
  };

  // Spread to avoid mutating the prop array; memoize to skip re-sort on unrelated re-renders
  const normalizedBills = useMemo(() => bills.map(expandBillRow), [bills]);
  const sorted = useMemo(() => [...normalizedBills].sort(sortFunction), [normalizedBills, sortFunction]);

  if (bills.length === 0) {
    return <div className='note'>None at present</div>;
  }

  const rendered = isTruncated ? sorted.slice(0, displayLimit) : sorted;
  const rows = rendered.map((bill, i) => {
    const { key, ...rest } = bill;
    return <Bill
      key={key || bill.identifier || String(i)}
      {...rest}
      hasAmendments={Boolean(bill.amendmentsUrl)}
    />;
  });
  const isFadeApplied = isTruncated && (rendered.length < sorted.length);

  return (
    <div>
      <table className={isFadeApplied ? 'table bottomFadeCss' : 'table'}>
        <tbody>{rows}</tbody>
      </table>
      <div className='note'>
        {!suppressCount && <span>Showing {rendered.length} of {bills.length}</span>}
        {(bills.length > displayLimit) && (
          <span>
            <span>. </span>
            <button className='inline-button' onClick={toggleDisplayLimit}>
              {isTruncated ? 'See all' : 'See fewer'}
            </button>
          </span>
        )}
      </div>
    </div>
  );
};

const tableRowCss = css`
  border-bottom: 2px solid #fff !important;
  td {
    padding: 0.2em 0.2em 0.5em 0.5em;
  }
`;

const tableBillCell = css`
  color: red;
`;

const statusColCss = css`
  width: 10em;

  @media screen and (max-width: 468px) {
    width: 7em;
  }
`;

const billLabelCss = css`
  font-style: italic;
  color: #666;
`;

const billCss = css`
  display: block;
  font-size: 1.15em;
  font-weight: 600;
  font-style: italic;
  padding: 0.2em 0.2em;
  margin-left: -0.2em;

  :hover {
    background-color: #cebc9f;
    color: #ce5a00 !important;
    text-decoration: none;
  }
`;

const identifierCss = css`
  font-style: normal;
  color: #444;
`;

const billInfoLineCss = css`
  color: #ae9864;
`;

const billLinkCss = css`
  margin-top: 0.3em;
  margin-right: 0.5em;
  display: inline-block;
  color: #ae9864;
  border: 1px solid #ae9864;
  padding: 0.5em 0.5em;

  :hover {
    color: #ce5a00;
    border: 1px solid #ce5a00;
    text-decoration: none;
  }
`;

const progressStepStyle = css`
  margin-bottom: 0.1em;
  font-size: 12px;

  .icon {
    display: inline-block;
    width: 1.2em;
    height: 1.2em;
    text-align: center;
    margin: 0.1em;
    margin-right: 0.5em;
  }
  
  .label {
    color: var(--gray4);
    display: inline-block;
    text-transform: uppercase;
    @media (max-width: 400px) {
      font-size: 12px;
    }
  }
`;

const pluralStory = val => (val !== 1) ? 'stories' : 'story';

const billTextAlias = identifier => {
  if (!identifier) return null;
  const billKey = identifier.replace(' ', '-');
  return publicPath(`/bill-texts/${billKey}/${billKey}.pdf`);
};

const Bill = ({ title, identifier, chamber, status, explanation, textUrl, hasBillText, fiscalNoteUrl, legalNoteUrl, vetoMemoUrl, vetoPollUrl, numArticles, sponsor, progress, hasAmendments }) => {
  const statusColor = statusColors(typeof status === 'string' ? status : status?.status);
  const stepLabels = billProgressStepLabels(chamber);
  const billTextUrl = publicPath(textUrl) || (hasBillText ? billTextAlias(identifier) : null);
  const fiscalNoteHref = publicPath(fiscalNoteUrl);
  const legalNoteHref = publicPath(legalNoteUrl);
  const vetoMemoHref = publicPath(vetoMemoUrl);
  const vetoPollHref = publicPath(vetoPollUrl);

  const [isAmendmentsModalOpen, setIsAmendmentsModalOpen] = useState(false);
  const [amendments, setAmendments] = useState([]);

  const handleOpenAmendmentsModal = async (e) => {
    e.preventDefault();
    const amendmentsList = await fetchDocumentList('amendments', identifier);
    setAmendments(amendmentsList);
    setIsAmendmentsModalOpen(true);
  };


  const progressSteps = Array.isArray(progress) && progress.length === COMPACT_PROGRESS_STEPS.length && progress.every(item => item === null || typeof item === 'string')
    ? COMPACT_PROGRESS_STEPS.map((step, index) => ({ step, status: progress[index] }))
    : progress;

  const progression = (progressSteps || [])
    .filter(d => COMPACT_PROGRESS_STEPS.includes(d.step))
    .filter(d => {
      if (d.step !== 'reconciliation') return true;
      return d.status !== 'skipped';
    })
    .map(d => {
      const symbol = billStatusSymbols[d.status] || billStatusSymbols.future;
      return (
        <div key={d.step} css={progressStepStyle}>
          <span className="icon" style={{ color: symbol.color }}>{symbol.icon}</span>
          <span className="label">{stepLabels[d.step]}</span>
        </div>
      );
    });

  return (
    <>
      <tr css={tableRowCss} key={identifier}>

        <td css={tableBillCell}>
          <Link href={`/bills/${billUrl(identifier)}`} prefetch={false}>
            <span css={billCss}>
              <span>📋</span> <span css={identifierCss}>{identifier}:</span> {title}
            </span>
          </Link>
          <div css={billLabelCss}>{explanation}</div>
          <div css={billInfoLineCss}>
            {sponsor && (
              <Link href={`/lawmakers/${lawmakerUrl(sponsor.name)}`} prefetch={false}>
                <span css={billLinkCss}>
                  {sponsor.name} <span css={css`color: ${partyColors(sponsor.party)}; opacity: 0.8;`}>({sponsor.party})</span>
                </span>
              </Link>
            )}
            {billTextUrl ? (
              <a href={billTextUrl} target="_blank" rel="noopener noreferrer">
                <span css={billLinkCss}>📃 Bill text</span>
              </a>
            ) : (
              <BillTextLink identifier={identifier} fallbackUrl={textUrl}>
                <span css={billLinkCss}>📃 Bill text</span>
              </BillTextLink>
            )}
            {fiscalNoteHref && (
              <a href={fiscalNoteHref} target="_blank" rel="noopener noreferrer">
                <span css={billLinkCss}>💵 Fiscal note</span>
              </a>
            )}
            {legalNoteHref && (
              <a href={legalNoteHref} target="_blank" rel="noopener noreferrer">
                <span css={billLinkCss}>🏛 Legal note</span>
              </a>
            )}
            {/* Only show amendments link if bill is in the amendments list */}
            {hasAmendments && (
              <a
                css={billLinkCss}
                href="#"
                onClick={handleOpenAmendmentsModal}
              >
                🖍 Proposed amendments
              </a>
            )}
            {vetoMemoHref && (
              <a css={billLinkCss} href={vetoMemoHref} target="_blank" rel="noopener noreferrer">
                🚫 Veto letter
              </a>
            )}
            {vetoPollHref && (
              <a css={billLinkCss} href={vetoPollHref} target="_blank" rel="noopener noreferrer">
                🗳 Veto poll
              </a>
            )}
            {/* {vetoMemoUrl && <a css={billLinkCss} href={vetoMemoUrl} target="_blank" rel="noopener noreferrer">🚫 Veto memo</a>} */}
            {(numArticles > 0) && (
              <Link href={`/bills/${billUrl(identifier)}`} prefetch={false}>
                <span css={billLinkCss}>📰 <strong>{numArticles}</strong> MTFP {pluralStory(numArticles)}</span>
              </Link>
            )}
          </div>
        </td>

        <td css={[statusColCss, css`border-left: 3px solid ${statusColor}`]}>
          <div>{progression}</div>
        </td>
      </tr>
      <DocumentModal
        isOpen={isAmendmentsModalOpen}
        onClose={() => setIsAmendmentsModalOpen(false)}
        documents={amendments}
        title={`Proposed amendments for ${identifier}`}
      />
    </>
  );
}

export default BillTable;
