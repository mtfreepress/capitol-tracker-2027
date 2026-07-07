import { format } from 'd3-format'
import { timeFormat, timeParse } from 'd3-time-format'

const BASE_PATH = process.env.BASE_PATH || ''

const publicAssetPath = value => {
  if (!value || typeof value !== 'string') return value
  if (/^[a-z][a-z0-9+.-]*:/i.test(value) || value.startsWith('//')) return value
  const path = value.startsWith('/') ? value : `/${value}`
  if (!BASE_PATH || path.startsWith(`${BASE_PATH}/`)) return path
  return `${BASE_PATH}${path}`
}

// Numeric displays
export const dollarFormat = format('$,.0f')
export const percentFormat = format('.0%')
export const numberFormat = format(',')
export const floatFormat = format('.01f')
// export const dateFormat = timeFormat('%-m/%-d/%y')
export const dateFormat = timeFormat('%b %-d')
export const dateFormatWithYear = timeFormat('%b %-d, %Y')
export const formatTime = timeFormat('%-I:%M %p, %-m/%-d/%y')
export const formatTimeLong = timeFormat('%-I:%M %p %b %-d, %Y')
export const dateFormatLong = timeFormat('%B %-d')
export const dateFormatWithWeekday = timeFormat('%A, %B %-d')
export const shortDateWithWeekday = timeFormat('%A, %b %-d')


// Routing
export const billUrl = identifier => identifier.substring(0, 2).toLowerCase() + '-' + identifier.substring(3,)
export const lawmakerUrl = name => name.replace(/\s/g, '-') // These have capitals on them
export const committeeUrl = name => name.replace(/\s/g, '-').replace(/,/g, '').toLowerCase()
export const urlize = text => text.replace(/'/g, '').replace(/\s/g, '-').toLowerCase()

// Documents
export const documentCache = {
  _documentIndex: null,
  _billsWithAmendments: null,
  
  clear() {
    this._documentIndex = null;
    this._billsWithAmendments = null;
  },
  
  getDocumentIndex() {
    return this._documentIndex;
  },
  
  setDocumentIndex(data) {
    this._documentIndex = data;
  },
  
  getBillsWithAmendments() {
    return this._billsWithAmendments;
  },
  
  setBillsWithAmendments(data) {
    this._billsWithAmendments = data;
  }
};


// Misc
export const parseDate = timeParse('%Y-%m-%d')
export const pluralize = value => (value === 1) ? '' : 's'
export const capitalize = string => `${string[0].toUpperCase()}${string.slice(1)}`
export const ordinalize = value => ({
  1: "First",
  2: "Second",
  3: "Third",
  4: "Fourth",
  5: "Fifth",
  6: "Sixth",
  7: "Seventh",
  8: "Eighth",
  9: "Ninth",
  10: "Tenth",
  11: "Eleventh",
  12: "Twelfth",
  13: "Thirteenth",
  14: "Fourteenth",
  15: "Fifteenth",
  16: "Sixteenth",
  17: "Seventeenth",
  18: "Eighteenth",
  19: "Nineteenth",
  20: "Twentieth",
})[value]
// Adapted from https://stackoverflow.com/questions/196972/convert-string-to-title-case-with-javascript
export const titleCase = string => string.replace(/\w\S*/g, txt => txt.charAt(0).toUpperCase() + txt.substr(1).toLowerCase())
  .replace('Mt', 'MT') // for addresses
export const cleanPhoneString = string => (string && string.replace(/\s|-|\(|\)/g, '')) || ''


// Adapted from https://stackoverflow.com/questions/14763997/javascript-array-to-sentence
export const listToText = (list) => {
  if (list.length === 1) {
    return list[0]
  } else if (list.length === 2) {
    return `${list[0]} and ${list[1]}`
  } else {
    return `${list.slice(0, list.length - 1).join(', ')} and ${list.slice(-1)}`
  }
}

// export async function fetchBillsWithAmendments() {
//   try {
//     // Use existing cache if available
//     if (documentIndexCache) {
//       return extractBillsWithAmendments(documentIndexCache);
//     }

//     // Use existing promise if a fetch is already in progress
//     if (!documentFetchPromise) {
//       documentFetchPromise = fetch('/capitol-tracker-2025/document-index.json')
//         .then(response => {
//           if (!response.ok) throw new Error('Document index not found');
//           return response.json();
//         })
//         .then(data => {
//           documentIndexCache = data;
//           documentFetchPromise = null;
//           return data;
//         })
//         .catch(error => {
//           console.error('Error loading document index:', error);
//           documentFetchPromise = null;
//           throw error;
//         });
//     }

//     const data = await documentFetchPromise;
//     return extractBillsWithAmendments(data);
//   } catch (error) {
//     console.error('Error determining bills with amendments:', error);
//     return [];
//   }
// }

// function extractBillsWithAmendments(data) {
//   if (data?.amendments) {
//     return Object.keys(data.amendments)
//       .filter(billId => data.amendments[billId]?.length > 0)
//       .map(billId => billId.replace('-', ' '));
//   }
//   return [];
// }

// Module-level promise reference deduplicate concurrent callers (e.g. multiple BillTable mounts)
let _billsFetchPromise = null;

export async function fetchBillsWithAmendments() {
  try {
    // Return cached result if available
    const cached = documentCache.getBillsWithAmendments();
    if (cached) return cached;

    // Reuse the in-flight promise so simultaneous callers share one network request
    if (!_billsFetchPromise) {
      _billsFetchPromise = fetch(publicAssetPath('/bills-with-amendments.txt'))
        .then(response => {
          if (!response.ok) throw new Error('Bills with amendments list not found');
          return response.text();
        })
        .then(text => {
          const bills = text.split('\n').filter(line => line.trim().length > 0);
          documentCache.setBillsWithAmendments(bills);
          return bills;
        })
        .catch(err => {
          _billsFetchPromise = null; // allow retry on next call
          throw err;
        });
    }

    return await _billsFetchPromise;
  } catch (error) {
    console.error('Error fetching bills with amendments:', error);
    return [];
  }
}

// Module-level promise reference to deduplicate concurrent document-index fetches
let _documentIndexPromise = null;
const _billActionsCache = new Map();
const _billActionsPromises = new Map();

const expandVoteCount = count => ({
  A: 0,
  E: 0,
  N: 0,
  O: 0,
  Y: 0,
  ...(count || {}),
})

const expandVoteRow = row => {
  if (!Array.isArray(row)) return row
  return {
    lastName: row[0],
    locale: row[1],
    name: row[2],
    option: row[3],
    party: row[4],
  }
}

const expandBillAction = action => ({
  ...action,
  recordings: action.recordings || [],
  vote: action.vote
    ? {
        ...action.vote,
        count: expandVoteCount(action.vote.count),
        demCount: expandVoteCount(action.vote.demCount),
        gopCount: expandVoteCount(action.vote.gopCount),
        thresholdRequired: action.vote.thresholdRequired || 'simple',
        votes: (action.vote.votes || []).map(expandVoteRow),
      }
    : null,
})

export async function fetchDocumentList(type, billId) {
  try {
    // convert bill format to match the document index
    const formattedBillId = billId.replace(' ', '-');

    // use cached index
    if (!documentCache.getDocumentIndex()) {
      if (!_documentIndexPromise) {
        _documentIndexPromise = fetch(publicAssetPath('/document-index.json'))
          .then(response => {
            if (!response.ok) throw new Error('Document index not found');
            return response.json();
          })
          .then(data => {
            documentCache.setDocumentIndex(data);
            return data;
          })
          .catch(err => {
            _documentIndexPromise = null;
            throw err;
          });
      }
      await _documentIndexPromise;
    }

    // return docs for bill or empty array if no docs
    return documentCache.getDocumentIndex()?.[type]?.[formattedBillId] || [];
  } catch (error) {
    console.error(`Error fetching ${type} documents:`, error);
    return [];
  }
}

export async function fetchBillActions(key) {
  try {
    if (!key) return [];
    if (_billActionsCache.has(key)) return _billActionsCache.get(key);
    if (!_billActionsPromises.has(key)) {
      const promise = fetch(publicAssetPath(`/bill-actions/${key}.json`))
        .then(response => {
          if (!response.ok) throw new Error(`Bill actions not found for ${key}`);
          return response.json();
        })
        .then(actions => {
          const safeActions = Array.isArray(actions) ? actions.map(expandBillAction) : [];
          _billActionsCache.set(key, safeActions);
          _billActionsPromises.delete(key);
          return safeActions;
        })
        .catch(err => {
          _billActionsPromises.delete(key);
          throw err;
        });
      _billActionsPromises.set(key, promise);
    }
    return await _billActionsPromises.get(key);
  } catch (error) {
    console.error(`Error fetching actions for ${key}:`, error);
    return [];
  }
}

export async function fetchVetoDocuments(billId) {
  const documents = await fetchDocumentList('veto-letters', billId);
  return documents.reduce((result, document) => {
    const value = `${document.name || ''} ${document.url || ''}`;
    if (/GovVeto/i.test(value)) {
      result.vetoMemoUrl = document.url;
    } else if (/Veto-Poll/i.test(value)) {
      result.vetoPollUrl = document.url;
    }
    return result;
  }, { vetoMemoUrl: null, vetoPollUrl: null });
}
// export const sortByIdentifier = (a, b) => {
// Not working
//   console.log(a, b)
//   const aChamber = a[0]
//   const bChamber = b[0]
//   const aNumber = +a.slice(2,)
//   const bNumber = +b.slice(2,)
//   console.log({ aChamber, bChamber, aNumber, bNumber })

//   // return true
// }
