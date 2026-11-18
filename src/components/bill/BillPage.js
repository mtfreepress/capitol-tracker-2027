import { sessionYear } from '../../config/session';
import MarkdownLink from '../common/MarkdownLink';
import React from "react";
import ReactMarkdown from 'react-markdown';

import Layout from '../../design/Layout';
import ContactUs from '../ContactUs';
import LinksList from '../LinksList';
import NewsletterSignup from '../NewsletterSignup';

import BillStatus from '../bill/Status';
import BillInfo from '../bill/Info';
import BillActions from '../bill/Actions';

const BillPage = ({ bill, howBillsMove }) => {
  const {
    key, identifier, identifierLong, title, status, progress, vetoProgress, chamber,
    lawsUrl, vetoMemoUrl, vetoPollUrl, articles,
    explanation, type,
    billPageText
  } = bill;

  return (
    <div>
      <Layout
        relativePath={`/bills/${key}`}
        pageTitle={`${identifierLong}: ${title} | ${sessionYear} MTFP Capitol Tracker`}
        pageDescription={"Bill text, sponsor, details and status."}
        socialTitle={`${identifierLong} | ${sessionYear} MTFP Capitol Tracker`}
        socialDescription={`Official short title: ${title}.`}
      >
        <h1>{identifierLong}: {title}</h1>
        <div>{explanation}</div>

        <BillStatus
          identifier={identifier}
          chamber={chamber}
          type={type}
          status={status}
          progress={progress}
          vetoProgress={vetoProgress}
        />

        <hr />

        <BillInfo bill={bill} />

        <ReactMarkdown components={{ a: MarkdownLink }}>{billPageText}</ReactMarkdown>

        {articles.length > 0 && (
          <div>
            <h3 id="mtfp-articles">Montana Free Press coverage</h3>
            <div>MTFP stories involving the bill</div>
            <LinksList articles={articles} />
          </div>
        )}

        <NewsletterSignup />

        <BillActions
          billKey={key}
          identifier={identifier}
          lawsUrl={lawsUrl}
          vetoMemoUrl={vetoMemoUrl}
          vetoPollUrl={vetoPollUrl}
          howBillsMove={howBillsMove}
        />

        <ContactUs />
      </Layout>
    </div>
  );
};

export default BillPage;
