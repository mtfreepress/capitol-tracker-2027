import React from 'react';
import BillTextLink from '../common/BillTextLink';
export default function BillTextControl({ identifier, fallbackUrl }) {
  return <BillTextLink identifier={identifier} fallbackUrl={fallbackUrl} absent={<span className="info-absent">📃 No bill text</span>}>
    <span>📃 Bill text</span>
  </BillTextLink>;
}
