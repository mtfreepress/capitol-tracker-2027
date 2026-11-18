import React from "react";
import Link from '../../components/InternalLink';
import { css } from "@emotion/react";

import ProgressTable from '../../components/reports/ProgressTable';
import Layout from '../../design/Layout.js';

import { getBills, progressReportRow, withShellData } from '../../lib/server-data';

const AllBillsProgress = ({ bills }) => {

    return (
        <div>
            <Layout>
                <h1>List of all bills</h1>
                <ProgressTable bills={bills} />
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
