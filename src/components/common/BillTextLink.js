import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import { fetchDocumentList } from '../../config/utils';

const firstDocumentUrl = (documents) => {
  if (!Array.isArray(documents) || documents.length === 0) return null;
  return documents[0]?.url || null;
};

const BillTextLink = ({
  identifier,
  fallbackUrl,
  children,
  absent = null,
  ...linkProps
}) => {
  const [indexedUrl, setIndexedUrl] = useState(null);

  useEffect(() => {
    let isMounted = true;

    const loadIndexedBillText = async () => {
      const documents = await fetchDocumentList('bill-texts', identifier);
      if (isMounted) {
        setIndexedUrl(firstDocumentUrl(documents));
      }
    };

    loadIndexedBillText();
    return () => {
      isMounted = false;
    };
  }, [identifier]);

  const href = indexedUrl || fallbackUrl;
  if (!href) return absent;

  return (
    <Link href={href} target="_blank" rel="noopener noreferrer" {...linkProps}>
      {children}
    </Link>
  );
};

export default BillTextLink;
