import BillCard from '../../components/bill/BillCard';
import { getBill, getBills } from '../../lib/server-data';

export async function getStaticPaths() {
    const bills = getBills();
    const paths = bills.map((bill) => ({
        params: { key: bill.key },
    }));

    return { paths, fallback: false };
}

export async function getStaticProps({ params }) {
    const bill = getBill(params.key);

    if (!bill) {
        return { notFound: true };
    }
    const billCardData = { ...bill };
    delete billCardData.actions;

    return {
        props: {
            bill: billCardData,
        },
    };
}

const Bill = ({ bill }) => {
    if (!bill) return <div>Bill not found</div>;

    return <BillCard bill={bill} />;
};

export default Bill;
