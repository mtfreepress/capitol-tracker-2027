import Layout from '../design/Layout';
import NotFoundContent from '../components/errors/NotFoundContent';
import { getCalendarIndex, withShellData } from '../lib/server-data';
export default function Custom404({ calendar }) {
  return <Layout pageTitle="Page Not Found | MTFP Capitol Tracker" pageDescription="The page you requested could not be found.">
    <NotFoundContent dateKeys={calendar.dateKeys} />
  </Layout>;
}
export async function getStaticProps() {
  return { props: withShellData({ calendar: getCalendarIndex() }) };
}
