import React, { useState, useMemo, useCallback } from 'react';
import { css } from '@emotion/react';
import Link from './InternalLink';
import DocumentModal from './common/DocumentModal';
import BillTextLink from './common/BillTextLink';
import { fetchDocumentList } from '../config/utils';
import { billStatusSymbols, billProgressStepLabels, statusColors, partyColors } from '../config/config';
import { billUrl, lawmakerUrl } from '../config/utils';

const DEFAULT_DISPLAY_LIMIT = 10;
const DEFAULT_SORT = (a, b) => +a.identifier.substring(3) - +b.identifier.substring(3);
const COMPACT_PROGRESS_STEPS = ['first committee', 'first chamber', 'second chamber', 'reconciliation', 'governor'];
const BASE_PATH = process.env.BASE_PATH || '';
const COMPACT_BILL_ROW_VERSION = 2;
const CHAMBER_VALUES = { h: 'house', s: 'senate' };
const STATUS_VALUES = { l: 'live', s: 'stalled', b: 'became-law' };
const PROGRESS_VALUES = { f: 'future', c: 'current', p: 'passed', b: 'blocked', s: 'skipped', '.': null };
const DOC_FIELDS = [
  ['textUrl', 2],
  ['fiscalNoteUrl', 4],
  ['legalNoteUrl', 8],
  ['amendmentsUrl', 16],
  ['vetoMemoUrl', 32],
  ['vetoPollUrl', 64],
];

const publicPath = value => {
  if (!value || typeof value !== 'string') return value ?? null;
  if (/^[a-z][a-z0-9+.-]*:/i.test(value) || value.startsWith('//')) return value;
  if (!value.startsWith('/')) return value;
  if (!BASE_PATH || value.startsWith(`${BASE_PATH}/`)) return value;
  return `${BASE_PATH}${value}`;
};

export const expandBillRow = row => {
  if (!Array.isArray(row)) return row;
  if (row[0] === COMPACT_BILL_ROW_VERSION) {
    const flags = row[6] || 0;
    const documents = Array.isArray(row[9]) ? row[9] : [];
    const extra = row[10] || {};
    const expanded = {
      key: row[1],
      title: row[2],
      identifier: row[3],
      chamber: CHAMBER_VALUES[row[4]] || row[4],
      status: STATUS_VALUES[row[5]] || row[5],
      explanation: extra.e,
      hasBillText: Boolean(flags & 1),
      numArticles: extra.n ?? null,
      sponsor: row[8] ? { name: row[8][0], party: row[8][1] } : null,
      progress: String(row[7] || '').split('').map(code => PROGRESS_VALUES[code] ?? null),
      governorStatusLabel: extra.g ?? null,
    };
    let documentIndex = 0;
    for (const [field, flag] of DOC_FIELDS) {
      expanded[field] = flags & flag ? documents[documentIndex++] : null;
    }
    return expanded;
  }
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

const billRowIdentifier = row => {
  if (Array.isArray(row)) {
    return row[0] === COMPACT_BILL_ROW_VERSION ? row[3] : row[2];
  }
  return row.identifier;
};

const defaultBillRowSort = (a, b) => +billRowIdentifier(a).substring(3) - +billRowIdentifier(b).substring(3);

const BillTable = ({ bills, suppressCount, sortFunction = DEFAULT_SORT, displayLimit = DEFAULT_DISPLAY_LIMIT, totalCount = bills.length, loadBills }) => {
  const [isTruncated, setIsTruncated] = useState(true);
  const [isLoading, setIsLoading] = useState(false);
  const [loadError, setLoadError] = useState(null);
  const [amendmentsModal, setAmendmentsModal] = useState({
    isOpen: false,
    identifier: null,
    documents: [],
  });

  const toggleDisplayLimit = useCallback(async () => {
    if (isLoading) return;
    setLoadError(null);
    if (isTruncated && loadBills && bills.length < totalCount) {
      setIsLoading(true);
      try {
        await loadBills();
      } catch {
        setLoadError('Could not load the full bill list. Please try again.');
        return;
      } finally {
        setIsLoading(false);
      }
    }
    setIsTruncated(current => !current);
  }, [bills.length, isLoading, isTruncated, loadBills, totalCount]);

  const handleOpenAmendmentsModal = useCallback(async (identifier) => {
    const amendmentsList = await fetchDocumentList('amendments', identifier);
    setAmendmentsModal({
      isOpen: true,
      identifier,
      documents: amendmentsList,
    });
  }, []);

  const handleCloseAmendmentsModal = useCallback(() => {
    setAmendmentsModal({
      isOpen: false,
      identifier: null,
      documents: [],
    });
  }, []);

  const sorted = useMemo(() => {
    if (sortFunction === DEFAULT_SORT) {
      return [...bills].sort(defaultBillRowSort);
    }
    return bills.map(expandBillRow).sort(sortFunction);
  }, [bills, sortFunction]);

  const renderedRows = useMemo(
    () => isTruncated ? sorted.slice(0, displayLimit) : sorted,
    [displayLimit, isTruncated, sorted]
  );
  const renderedBills = useMemo(() => renderedRows.map(expandBillRow), [renderedRows]);

  if (bills.length === 0) {
    return <div className='note'>None at present</div>;
  }
  const rows = renderedBills.map((bill, i) => {
    const { key, ...rest } = bill;
    return <Bill
      key={key || bill.identifier || String(i)}
      {...rest}
      hasAmendments={Boolean(bill.amendmentsUrl)}
      onOpenAmendments={handleOpenAmendmentsModal}
    />;
  });
  const isFadeApplied = isTruncated && (renderedBills.length < totalCount);

  return (
    // Give standalone SSR tables one Emotion context so sibling rows share CSS.
    // In Astro there is no surrounding styled React layout to provide that cache.
    <div css={css``}>
      <table className={isFadeApplied ? 'table bottomFadeCss' : 'table'}>
        <tbody>{rows}</tbody>
      </table>
      <div className='note'>
        {!suppressCount && <span>Showing {renderedBills.length} of {totalCount}</span>}
        {(totalCount > displayLimit) && (
          <span>
            <span>. </span>
            <button className='inline-button' onClick={toggleDisplayLimit} disabled={isLoading} aria-busy={isLoading}>
              {isLoading ? 'Loading bills...' : isTruncated ? 'See all' : 'See fewer'}
            </button>
          </span>
        )}
      </div>
      {loadError && <div role="alert">{loadError}</div>}
      <DocumentModal
        isOpen={amendmentsModal.isOpen}
        onClose={handleCloseAmendmentsModal}
        documents={amendmentsModal.documents}
        title={`Proposed amendments for ${amendmentsModal.identifier || ''}`}
      />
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

const Bill = React.memo(({ title, identifier, chamber, status, explanation, textUrl, hasBillText, fiscalNoteUrl, legalNoteUrl, vetoMemoUrl, vetoPollUrl, numArticles, sponsor, progress, hasAmendments, onOpenAmendments }) => {
  const statusColor = statusColors(typeof status === 'string' ? status : status?.status);
  const stepLabels = billProgressStepLabels(chamber);
  const billTextUrl = publicPath(textUrl) || (hasBillText ? billTextAlias(identifier) : null);
  const fiscalNoteHref = publicPath(fiscalNoteUrl);
  const legalNoteHref = publicPath(legalNoteUrl);
  const vetoMemoHref = publicPath(vetoMemoUrl);
  const vetoPollHref = publicPath(vetoPollUrl);

  const handleOpenAmendmentsModal = (e) => {
    e.preventDefault();
    onOpenAmendments(identifier);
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
                  {sponsor.name} <span style={{ color: partyColors(sponsor.party), opacity: 0.8 }}>({sponsor.party})</span>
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

        <td css={statusColCss} style={{ borderLeft: `3px solid ${statusColor}` }}>
          <div>{progression}</div>
        </td>
    </tr>
  );
});

export default BillTable;
