import React, { useEffect, useState } from 'react';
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
  const [documentLookup, setDocumentLookup] = useState({ loaded: false, url: null });

  useEffect(() => {
    let isMounted = true;
    setDocumentLookup({ loaded: false, url: null });

    const loadIndexedBillText = async () => {
      const documents = await fetchDocumentList('bill-texts', identifier);
      if (isMounted) {
        setDocumentLookup({ loaded: true, url: firstDocumentUrl(documents) });
      }
    };

    loadIndexedBillText();
    return () => {
      isMounted = false;
    };
  }, [identifier]);

  if (!documentLookup.loaded) {
    return <span>{children}</span>;
  }

  const href = documentLookup.url || fallbackUrl;
  if (!href) return absent;

  return (
    <a href={href} target="_blank" rel="noopener noreferrer" {...linkProps}>
      {children}
    </a>
  );
};

export default BillTextLink;
