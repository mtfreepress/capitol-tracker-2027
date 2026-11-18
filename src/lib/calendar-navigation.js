// Shared, browser-safe selection for the calendar entry route.
export function calendarRedirect(index, now = new Date()) {
  if (index.mostRecentActiveDay) return index.mostRecentActiveDay;
  const todayKey = `${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}-${now.getFullYear()}`;
  if (index.dateKeys.includes(todayKey)) return todayKey;
  return index.dateKeys.reduce((closest, key) => {
    const [month, day, year] = key.split('-').map(Number);
    const distance = Math.abs(new Date(year, month - 1, day) - now);
    return !closest || distance < closest.distance ? { key, distance } : closest;
  }, null)?.key || null;
}

