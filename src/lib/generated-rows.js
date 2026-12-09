// One in-flight request per generated URL; failed requests are retryable.
const requests = new Map();
export function loadGeneratedRows(url, kind = 'bills', expectedCount) {
  const key = `${kind}:${url}:${expectedCount ?? ''}`;
  if (!requests.has(key)) {
    const request = fetch(url).then(async response => {
      if (!response.ok) throw new Error('Generated data request failed');
      const rows = await response.json();
      const valid = Array.isArray(rows) && (expectedCount === undefined || rows.length === expectedCount) && rows.every(row => Array.isArray(row) && (
        kind === 'bills' ? row[0] === 2 && typeof row[3] === 'string'
          : kind === 'lookup-bills' ? row.length === 3 && row.every(value => typeof value === 'string')
            : row.length === 9 && row.slice(0, 6).every(value => typeof value === 'string') && [0, 1].includes(row[8])
      ));
      if (!valid) throw new Error('Invalid generated data');
      return rows;
    }).catch(error => { requests.delete(key); throw error; });
    requests.set(key, request);
  }
  return requests.get(key);
}
