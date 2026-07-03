// pages/_app.js
import '../styles/globals.css';
import { css, Global } from '@emotion/react';
import { ShellDataProvider } from '../lib/shell-context';

export default function MyApp({ Component, pageProps }) {
  const { shellData, ...componentProps } = pageProps;
  return (
    <ShellDataProvider value={shellData}>
      <Component {...componentProps} />
    </ShellDataProvider>
  );
}
