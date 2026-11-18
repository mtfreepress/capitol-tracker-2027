import { sessionYear } from '../../config/session';
import React, { useMemo } from "react";
import CommitteeIntro from './Intro';
import Layout from '../../design/Layout';
import ContactUs from '../ContactUs';
import NewsletterSignup from '../NewsletterSignup';
import BillTable, { expandBillRow } from '../BillTable';
import { shortDateWithWeekday } from '../../config/utils';

const getDay = d => shortDateWithWeekday(new Date(d));

// Normalize a bill identifier for comparison (e.g. "HB 1", "HB-1", "hb1" → "HB1")
const normalizeBillId = (id) => {
    if (!id) return '';
    return id.replace(/\s+|-/g, '').toUpperCase();
};

// Build a Set of normalized bill ids from an array, for O(1) membership checks
const buildNormalizedSet = (ids) => {
    if (!ids || ids.length === 0) return new Set();
    return new Set(ids.map(normalizeBillId));
};

const CommitteePage = ({ committee, bills }) => {
    const basePath = process.env.BASE_PATH || '';
    const billRows = useMemo(() => bills.map(expandBillRow), [bills]);

    const {
        key, name, time, type, billCount, billsWithdrawn,
        billsUnscheduled, billsScheduledByDay, billsAwaitingVote,
        billsFailed, billsAdvanced, billsBlasted, members, committeePageText
    } = committee;

    // Build Sets once so each category lookup is O(1) instead of O(category_size)
    const unscheduledSet   = buildNormalizedSet(billsUnscheduled);
    const awaitingVoteSet  = buildNormalizedSet(billsAwaitingVote);
    const withdrawnSet     = buildNormalizedSet(billsWithdrawn);
    const failedSet        = buildNormalizedSet(billsFailed);
    const advancedSet      = buildNormalizedSet(billsAdvanced);
    const blastedSet       = buildNormalizedSet(billsBlasted);

    // Build a Map from normalized identifier → bill object for O(1) day-schedule lookups
    const billByNormalizedId = new Map(billRows.map(d => [normalizeBillId(d.identifier), d]));

    // Single pass: categorize each bill instead of 6 separate filter passes
    const unscheduledBills  = [];
    const awaitingVoteBills = [];
    const withdrawnBills    = [];
    const failedBills       = [];
    const passedBills       = [];
    const blastedBills      = [];

    for (const bill of billRows) {
        const nid = normalizeBillId(bill.identifier);
        if (unscheduledSet.has(nid))  unscheduledBills.push(bill);
        if (awaitingVoteSet.has(nid)) awaitingVoteBills.push(bill);
        if (withdrawnSet.has(nid))    withdrawnBills.push(bill);
        if (failedSet.has(nid))       failedBills.push(bill);
        if (advancedSet.has(nid))     passedBills.push(bill);
        if (blastedSet.has(nid))      blastedBills.push(bill);
    }

    const scheduledBillsByDay = billsScheduledByDay
        ? billsScheduledByDay.map(day => ({
            date: day.day,
            // Map scheduled identifiers directly to bill objects via the lookup map
            bills: (day.bills || []).map(id => billByNormalizedId.get(normalizeBillId(id))).filter(Boolean),
        }))
        : [];

    // create a combined unheard bills array (both unscheduled and scheduled)
    const unheard = Array.from(new Set(
        [...unscheduledBills, ...scheduledBillsByDay.flatMap(d => d.bills)]
    ));


    return (
        <Layout
            relativePath={`/committees/${key}`}
            pageTitle={`${name} | ${sessionYear} MTFP Capitol Tracker`}
            pageDescription={`${name} members and bills.`}
            socialTitle={`${name} | ${sessionYear} MTFP Capitol Tracker`}
            socialDescription={`${name} members and bills.`}
        >
            <CommitteeIntro committee={committee} />

            <h2>Committee Bills ({billCount})</h2>

            <h3 id="awaiting-hearing">🗓 Awaiting hearing ({unheard.length})</h3>

            {scheduledBillsByDay.map(day => (
                <div key={day.date}>
                    <h4>Hearing set {getDay(day.date)}</h4>
                    <BillTable bills={day.bills} suppressCount={true} />
                </div>
            ))}

            <h4>Unscheduled</h4>
            <BillTable bills={unscheduledBills} displayLimit={5} />

            <NewsletterSignup />

            <h3 id="awaiting-votes">⌛️ Heard, awaiting vote ({awaitingVoteBills.length})</h3>
            <BillTable bills={awaitingVoteBills} displayLimit={5} />

            <h3>🚫 Withdrawn ({withdrawnBills.length})</h3>
            <BillTable bills={withdrawnBills} displayLimit={5} />

            <h3 id="failed">🚫 Voted down ({failedBills.length})</h3>
            <BillTable bills={failedBills} displayLimit={5} />

            <h3 id="passed">✅ Voted forward ({passedBills.length})</h3>
            <BillTable bills={passedBills} displayLimit={5} />

            {blastedBills.length > 0 && (
                <>
                    <h3 id="blasted">🧨 Blasted from committee</h3>
                    <div className="note">Blast motions on the House or Senate floor pull bills from committee for debate there.</div>
                    <BillTable bills={blastedBills} />
                </>
            )}

            <ContactUs />
        </Layout>
    );
};

export default CommitteePage;
