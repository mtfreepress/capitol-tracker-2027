import React from "react";
import Link from 'next/link';
import { css } from "@emotion/react";

import Layout from '../../design/Layout.js';

import { dateFormat } from '../../config/utils.js';
import { getBills, progressReportRow, withShellData } from '../../lib/server-data';

const tableStyle = css`
    td {
        width: 100px;
        font-size: 0.9em;
        padding: 0.5em;
        border: 1px solid var(--tan1);
    }
`;

const STEP_ICONS = {
    'future': ' ',
    'current': '✴️',
    'passed': '✅',
    'blocked': '🛑',
    'skipped': ' ',
};

const AllBillsProgress = ({ bills }) => {
    const rows = bills.map(bill => {
        const dataCells = bill.progress.map((step, index) => (
            <td key={`${index}-${step[2] || ''}`}>
                <div><strong>{step[1]}</strong></div>
                <div>{STEP_ICONS[step[0]]} {step[2] && dateFormat(new Date(step[2]))}</div>
            </td>
        ));

        return (
            <tr key={bill.key}>
                <td><Link href={`/bills/${bill.key}`} prefetch={false}>{bill.identifier}</Link></td>
                {dataCells}
            </tr>
        );
    });

    return (
        <div>
            <Layout>
                <h1>List of all bills</h1>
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
            </Layout>
        </div>
    );
}

export async function getStaticProps() {
    return {
        props: withShellData({
            bills: getBills().map(progressReportRow),
        }),
    };
}

export default AllBillsProgress;
