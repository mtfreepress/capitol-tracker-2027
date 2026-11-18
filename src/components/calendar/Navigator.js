import React from 'react';
import CalendarNavigator from '../CalendarNavigator';

// The navigator needs activity flags, not complete event/vote records.
export default function CompactCalendarNavigator({ days, currentPageDate }) {
  const dates = days.map(([key, active]) => ({ key, date: key.replaceAll('-', '/'),
    hearings: active ? [1] : [], floorDebates: [], finalVotes: [] }));
  return <CalendarNavigator dates={dates} currentPageDate={currentPageDate} />;
}
