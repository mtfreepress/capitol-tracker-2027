import BillPage from '../../components/bill/BillPage';
import { getBill, getBillActions, getBills, getProcessAnnotations, withShellData } from '../../lib/server-data';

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
    const processAnnotations = getProcessAnnotations();
    const howBillsMove = processAnnotations.find(item => item.key === "howBillsMove")?.content || null;

    return { 
        props: withShellData({ 
            bill: {
                ...bill,
                actions: actions
            },
            howBillsMove,
        }) 
    };
}

const Bill = ({ bill, howBillsMove }) => {
    if (!bill) return <div>Bill not found</div>;

    return <BillPage bill={bill} howBillsMove={howBillsMove} />;
};

export default Bill;
