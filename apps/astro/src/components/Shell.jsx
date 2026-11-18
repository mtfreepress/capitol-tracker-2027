import { ShellDataProvider } from '../../../../src/lib/shell-context';
import Header from '../../../../src/design/Header';
import Nav from '../../../../src/design/Nav';
import ContactUs from '../../../../src/components/ContactUs';

export function Masthead({ shellData }) {
  return <ShellDataProvider value={shellData}><Header /><div style={{ position: 'sticky', top: 0, backgroundColor: 'white', margin: '-10px', padding: '10px', marginBottom: 0, paddingBottom: 0, zIndex: 1000 }}><Nav /></div></ShellDataProvider>;
}

export function Contact({ shellData }) {
  return <ShellDataProvider value={shellData}><ContactUs /></ShellDataProvider>;
}
