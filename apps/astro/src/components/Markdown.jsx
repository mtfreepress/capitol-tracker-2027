import ReactMarkdown from 'react-markdown';
import MarkdownLink from '../../../../src/components/common/MarkdownLink';

// Astro slots are rendered HTML; pass the original Markdown as a string prop.
export default function Markdown({ text }) {
  return <ReactMarkdown components={{ a: MarkdownLink }}>{text}</ReactMarkdown>;
}
