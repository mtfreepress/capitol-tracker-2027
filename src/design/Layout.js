import { css } from "@emotion/react";
import Head from 'next/head';
import { useRouter } from 'next/router';
import { sessionYear, featureImage as defaultFeatureImage } from '../config/session';
import { articleMetadata } from '../lib/metadata';
import Script from 'next/script'
import PropTypes from "prop-types";

import "../styles/base.css"

import Header from './Header'
import Nav from './Nav'
import Footer from './Footer'

import { metaData } from "@/config";

const bodyStyle = css`
    position: relative;
`

const contentStyle = css`
    padding: 10px;
    padding-top: 0;
    max-width: 800px;
    margin: auto;
`

const navCss = css`
  position: sticky;
  top: 0px;
  background-color: white;
  margin: -10px;
  padding: 10px;
  margin-bottom: 0;
  padding-bottom: 0;
  z-index: 1000;
`;

const Layout = ({ 
  pageTitle,
  pageDescription,
  pageFeatureImage,
  pageFeatureImageWidth,
  pageFeatureImageHeight,
  relativePath,
  socialTitle,
  socialDescription,
  children, 
  location 
}) => {
  
  const {
    baseUrl,
  } = metaData

  const router = useRouter();
  const currentPath = relativePath ?? router.asPath.split(/[?#]/)[0];
  pageTitle = pageTitle || `${sessionYear} Montana Capitol Tracker | Montana Free Press`;
  const pageUrl = currentPath === '/' ? `${baseUrl}/` : `${baseUrl}${currentPath.replace(/\/$/, '')}/`
  const featureImage = pageFeatureImage ?  `${baseUrl}/${pageFeatureImage}` : `${baseUrl}/${defaultFeatureImage}`
  return (
    <div>
      <Head>
        <meta charSet="utf-8" />
        <script type="application/ld+json" dangerouslySetInnerHTML={{
          __html: articleMetadata({ title: pageTitle, url: pageUrl, image: featureImage }),
        }} />
        <meta name="robots" content="noindex, nofollow" />
        <title>{pageTitle}</title>
        <meta name="description" content={pageDescription} />
        <meta name="image" content={featureImage} />
        <link rel="canonical" href={pageUrl} />
        {/* OpenGraph / FB */}
        <meta property="og:url" content={pageUrl} />
        <meta property="og:locale" content="en_US" />
        <meta property="og:site_name" content={`${sessionYear} Capitol Tracker | Montana Free Press`} />
        <meta property="og:title" content={socialTitle || pageTitle } />
        <meta property="og:image" content={featureImage} />
        <meta property="og:image:width" content={pageFeatureImageWidth || "1920"} />
        <meta property="og:image:height" content={pageFeatureImageHeight || "1080"} />
        <meta property="og:type" content="website" />
        {/* Twitter */}
        <meta name="twitter:card" content="summary_large_image" />
        <meta name="twitter:creator" content="@mtfreepress" />
        <meta name="twitter:title" content={socialTitle || pageTitle} />
        <meta name="twitter:image" content={featureImage} />
        <meta name="twitter:description" content={socialDescription || pageDescription} />

      </Head>
      {/* Google Analytics */}
      <Script async src="https://www.googletagmanager.com/gtag/js?id=G-S068DPGXET"></Script>
      <Script id="ga">
        {`
        window.dataLayer = window.dataLayer || [];
        function gtag(){window.dataLayer.push(arguments);}
        gtag('js', new Date());
        
        gtag('config', 'G-S068DPGXET');
      `}
      </Script>
      <div css={bodyStyle}>
        <div css={contentStyle}>
          <Header />

          <div css={navCss}>
            <Nav location={location} />
          </div>

          <main>{children}</main>
        </div>

        <Footer />
         {/* Parsely analytics */}
         <Script id="parsely-cfg" src="https://cdn.parsely.com/keys/montanafreepress.org/p.js"></Script>
      </div>
    </div>
  );
};

Layout.propTypes = {
  children: PropTypes.node.isRequired,
  location: PropTypes.object,
};

export default Layout;
