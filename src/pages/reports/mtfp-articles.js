import { sessionYear } from '../../config/session';
import React from "react";
import Link from '../../components/InternalLink';
import Layout from '../../design/Layout';
import { articleDate } from '../../lib/timestamps';
import { getArticles, getBills, getLawmakers, withShellData } from '../../lib/server-data';
import { linkArticleTags } from '../../lib/article-links';

import ArticleList from '../../components/reports/Articles';

const Articles = ({ articles }) => {
    return (
        <div>
            <Layout>
                <h1>MTFP articles about the {sessionYear} Legislature</h1>
                <ArticleList articles={articles} />
            </Layout>
        </div>
    );
};

export async function getStaticProps() {
    return {
        props: withShellData({
            articles: linkArticleTags(getArticles(), getBills(), getLawmakers()),
        }),
    };
}

export default Articles;
