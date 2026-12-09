import React from 'react'
import { css } from '@emotion/react'
import LawmakerTable from '../components/LawmakerTable'


const sideBySideTableCss = css`
  display: flex;
  flex-wrap: wrap;
  margin: -0.5em;
`
const tableContainerCss = css`
  flex: 1 0 300px;
  min-width: 380px;
  margin: 0.5em;
`

const expandLawmakerRow = row => Array.isArray(row)
  ? {
      key: row[0],
      name: row[1],
      party: row[2],
      district: row[3],
      locale: row[4],
      imageSlug: row[5],
    }
  : row;

const Roster = ({ lawmakers }) => {
  const rows = lawmakers.map(expandLawmakerRow);
  return (
    <div>
      <div css={sideBySideTableCss}>
        <div css={tableContainerCss}>
          <h4>Republicans</h4>
          <LawmakerTable lawmakers={rows.filter(d => d.party === 'R')} />
        </div>
        <div css={tableContainerCss}>
          <h4>Democrats</h4>
          <LawmakerTable lawmakers={rows.filter(d => d.party === 'D')} />
        </div>
      </div>
    </div>
  )
}

export default Roster
