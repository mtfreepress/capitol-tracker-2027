import React from 'react';
import TruncatedContainer from '../TruncatedContainer';
import Roster from '../Roster';
export default function ChamberRoster({ lawmakers }) {
  return <TruncatedContainer height={600} closedText="See full roster" openedText="See less" defaultOpen={true}><Roster lawmakers={lawmakers} /></TruncatedContainer>;
}
