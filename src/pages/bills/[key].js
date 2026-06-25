import BillPage from '../../components/bill/BillPage';
import { getBill, getBillActions, getBills } from '../../lib/server-data';

export async function getStaticPaths() {
    const bills = getBills();
    const paths = bills.map(bill => ({
        params: { key: bill.key },
    }));

    return { paths, fallback: false };
}

export async function getStaticProps({ params }) {
    const bill = getBill(params.key);
    
    if (!bill) {
        return { notFound: true };
    }

    const actions = getBillActions(bill.identifier);

    return { 
        props: { 
            bill: {
                ...bill,
                actions: actions
            } 
        } 
    };
}

const Bill = ({ bill }) => {
    if (!bill) return <div>Bill not found</div>;

    return <BillPage bill={bill} />;
};

export default Bill;
