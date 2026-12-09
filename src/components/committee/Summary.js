import React from "react";
import { css } from '@emotion/react';
import Link from '../InternalLink';
import {
    percentFormat,
} from '../../config/utils';

const committeeSummaryStyle = css`
    display: flex;
    flex-wrap: wrap;

    .item {
        flex: 1 1 auto;
        border: 1px solid var(--tan4);
        background-color: var(--tan1);
        margin: 0.2em;
        padding: 0.2em 0.5em;
    }
    .item.main {
        border: 1px solid var(--tan5);
    }
    .num {
        font-size: 1.15em;
    }
`;

const CommitteeSummary = (props) => {
    const {
        committeeKey,
        billCount,
        billsUnscheduled,
        billsScheduled,
        billsAwaitingVote,
        billsFailed,
        billsAdvanced,
        billsBlasted
    } = props;

    const unheard = Array.from(new Set(
        billsUnscheduled.concat(billsScheduled)
    ));

    return (
        <div css={committeeSummaryStyle}>
            <div className="item main">
                <strong className="num">{billCount}</strong> bills considered
            </div>
            <div className="item">
                <strong className="num">{unheard.length}</strong> <Link href={`/committees/${committeeKey}#awaiting-hearing`} prefetch={false}>awaiting hearing</Link>
            </div>
            <div className="item">
                <strong className="num">{billsAwaitingVote.length}</strong> <Link href={`/committees/${committeeKey}#awaiting-votes`} prefetch={false}>awaiting votes</Link>
            </div>
            <div className="item">
                <strong className="num">{billsFailed.length}</strong> ({percentFormat(billsFailed.length / billCount || 0)}) <Link href={`/committees/${committeeKey}#failed`} prefetch={false}>voted down</Link>
            </div>
            <div className="item">
                <strong className="num">{billsAdvanced.length}</strong> ({percentFormat(billsAdvanced.length / billCount || 0)}) <Link href={`/committees/${committeeKey}#passed`} prefetch={false}>voted forward</Link>
            </div>
        </div>
    );
}

export default CommitteeSummary;
