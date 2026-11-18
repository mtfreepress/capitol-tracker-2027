import React from 'react';
import { css } from '@emotion/react';
import Link from '../InternalLink';

const tableStyle = css`
    td {
        width: 100px;
        font-size: 0.9em;
        padding: 0.5em;
        border: 1px solid var(--tan1);
    }
`;

const STEP_ICONS = {
    f: ' ',
    c: '✴️',
    p: '✅',
    b: '🛑',
    s: ' ',
};

const LABELS = {
    A: 'Advanced',
    AS: 'Amendment suggested',
    BU: 'Became law unsigned',
    BL: 'Became law with line-item vetoes',
    BM: 'Blast motion not taken up',
    FH: 'Failed in House',
    FS: 'Failed in Senate',
    I: 'Introduced',
    MD: 'Missed deadline',
    NA: 'No agreement between chambers',
    NC: 'No committee action before deadline',
    NR: 'Not required',
    P: 'Passed',
    PH: 'Passed House',
    PS: 'Passed Senate',
    PE: 'Pending',
    S: 'Signed',
    T: 'Tabled',
    V: 'Vetoed',
    VP: 'Veto Override Pending',
    VO: 'Veto Overridden',
    W: 'Withdrawn',
};

export default function ProgressTable({ bills }) {
    const rows = bills.map(bill => {
        const dataCells = bill.p.map((step, index) => (
            <td key={`${index}-${step[2] || ''}`}>
                <div><strong>{LABELS[step[1]] || step[1]}</strong></div>
                <div>{STEP_ICONS[step[0]] || ' '} {step[2]}</div>
            </td>
        ));

        return (
            <tr key={bill.k}>
                <td><Link href={`/bills/${bill.k}`} prefetch={false}>{bill.i}</Link></td>
                {dataCells}
            </tr>
        );
    });

    return (
                <table css={tableStyle}>
                    <thead>
                        <tr>
                            <th>Bill</th>
                            <th>Introduction</th>
                            <th>First chamber committees</th>
                            <th>First chamber floor</th>
                            <th>Second chamber</th>
                            <th>Reconciliation</th>
                            <th>Governor</th>
                        </tr>
                    </thead>
                    <tbody>
                        {rows}
                    </tbody>
                </table>
    );
}
