import React from 'react';
import { css } from '@emotion/react';
import BillLookup from '../input/BillLookup';
import LawmakerLookup from '../input/LawmakerLookup';
import DistrictLookup from '../input/DistrictLookup';
import { loadGeneratedRows } from '../../lib/generated-rows';

export default function Lookup({ kind, url }) {
  const load = () => loadGeneratedRows(url, kind === 'bill' ? 'lookup-bills' : 'lookup-lawmakers');
  return <div css={css``} data-lookup-url={url}>
    {kind === 'bill' ? <BillLookup bills={[]} loadBills={load} />
      : kind === 'lawmaker' ? <LawmakerLookup lawmakers={[]} loadLawmakers={load} />
        : <DistrictLookup lawmakers={[]} loadLawmakers={load} />}
  </div>;
}
