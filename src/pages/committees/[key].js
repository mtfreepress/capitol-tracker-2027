import CommitteePage from '../../components/committee/CommitteePage';
import { compactBillTableRow, getBills, getCommittee, getCommittees, withShellData } from '../../lib/server-data';

export async function getStaticPaths() {
    const committees = getCommittees();
    const paths = committees.map(committee => ({
        params: { key: committee.key },
    }));

    return { paths, fallback: false };
}

const normalizeBillId = (id) => {
    if (!id) return '';
    return id.replace(/\s+|-/g, '').toUpperCase();
  };

export async function getStaticProps({ params }) {
    const committee = getCommittee(params.key);
    const bills = getBills();
    // Use a Set for O(1) membership checks instead of O(n) array.includes()
    const normalizedCommitteeBillsSet = new Set(committee.bills.map(normalizeBillId));
    const relevantBills = bills.filter(bill =>
        normalizedCommitteeBillsSet.has(normalizeBillId(bill.identifier))
    );

    return {
        props: withShellData({
            committee,
            bills: relevantBills.map(compactBillTableRow),
        }),
    };
}

const Committee = ({ committee, bills }) => {
    return <CommitteePage committee={committee} bills={bills} />;
};

export default Committee;
