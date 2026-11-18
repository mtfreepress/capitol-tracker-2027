import React from 'react';
import Link from '../InternalLink';
import { articleDate as presentDate } from '../../lib/timestamps';

export default function Articles({ articles }) {
  return (
                <div>
                    {articles.map(article => {
                        return (
                            <div key={article.title} style={{ borderBottom: '1px solid #666' }}>
                                <h4><a href={article.link}>{article.title}</a></h4>
                                <div className="note">{article.author} • {presentDate(article.date)}</div>
                                <div style={{ display: 'flex', flexWrap: 'wrap' }}>
                                    <div style={{ flex: '1 0 150px' }}>Lawmakers:
                                        <ul>
                                            {article.lawmakerLinks.map(({ label, href }, index) => (
                                                <li key={index}>{href ? <Link href={href}>{label}</Link> : label}</li>
                                            ))}
                                        </ul>
                                    </div>
                                    <div style={{ flex: '1 0 150px' }}>Bills:
                                        <ul>
                                            {article.billLinks.map(({ label, href }, index) => (
                                                <li key={index}>{href ? <Link href={href}>{label}</Link> : label}</li>
                                            ))}
                                        </ul>
                                    </div>
                                </div>
                            </div>
                        );
                    })}
                </div>
  );
}
