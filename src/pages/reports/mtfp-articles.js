import React from "react";
import Link from '../../components/InternalLink';
import Layout from '../../design/Layout';
import { dateFormatWithYear, billUrl, lawmakerUrl } from '../../config/utils';
import { getArticles, withShellData } from '../../lib/server-data';

const presentDate = date => date ? dateFormatWithYear(new Date(date)) : null;

const Articles = ({ articles }) => {
    return (
        <div>
            <Layout>
                <h1>MTFP articles about the 2025 Legislature</h1>
                <div>
                    {articles.map(article => {
                        return (
                            <div key={article.title} style={{ borderBottom: '1px solid #666' }}>
                                <h4><a href={article.link}>{article.title}</a></h4>
                                <div className="note">{article.author} • {presentDate(article.date)}</div>
                                <div style={{ display: 'flex', flexWrap: 'wrap' }}>
                                    <div style={{ flex: '1 0 150px' }}>Lawmakers:
                                        <ul>
                                            {article.lawmakerTags.map(tag => (
                                                <li key={tag}><Link href={`/lawmakers/${lawmakerUrl(tag)}`} prefetch={false}>{tag}</Link></li>
                                            ))}
                                        </ul>
                                    </div>
                                    <div style={{ flex: '1 0 150px' }}>Bills:
                                        <ul>
                                            {article.billTags.map(tag => (
                                                <li key={tag}><Link href={`/bills/${billUrl(tag)}`} prefetch={false}>{tag}</Link></li>
                                            ))}
                                        </ul>
                                    </div>
                                </div>
                            </div>
                        );
                    })}
                </div>
            </Layout>
        </div>
    );
};

export async function getStaticProps() {
    return {
        props: withShellData({
            articles: getArticles(),
        }),
    };
}

export default Articles;
