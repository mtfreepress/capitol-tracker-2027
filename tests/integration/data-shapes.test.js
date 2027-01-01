import { describe, it, expect } from 'vitest'
import { readFileSync } from 'fs'
import { join } from 'path'

import { findPreview } from '../../scripts/local-preview.cjs'

const preview = findPreview()
const readJson = (filename) => {
  const artifacts = join(preview.workspace, '.artifacts')
  const { releaseId } = JSON.parse(readFileSync(join(artifacts, 'current.json'), 'utf8'))
  const data = join(artifacts, 'releases', releaseId, 'data')
  const file = filename === 'calendar.json' ? 'calendar/index.json'
    : ['bills.json', 'lawmakers.json', 'committees.json'].includes(filename)
      ? `collections/${filename}` : `pages/${filename}`
  return JSON.parse(readFileSync(join(data, file), 'utf8'))
}

// Fresh checkouts have no generated release until npm run local:refresh.
const describeRelease = describe.runIf(preview !== null)

describeRelease('current session', () => {
  it('identifies the 2027 tracker and 70th Legislature on the homepage', () => {
    const html = readFileSync(join(preview.workspace, 'build-astro/index.html'), 'utf8')
    expect(html).toContain('2027 Capitol Tracker')
    expect(html).toContain('70th Montana Legislature')
    expect(html).not.toContain('69th Montana Legislature')
  })
})

// bills.json

describeRelease('bills.json', () => {
  it('is a non-empty array', () => {
    const bills = readJson('bills.json')
    expect(Array.isArray(bills)).toBe(true)
    expect(bills.length).toBeGreaterThan(0)
  })

  it('each bill has required fields', () => {
    const bills = readJson('bills.json')
    for (const bill of bills.slice(0, 20)) {
      expect(bill).toHaveProperty('key')
      expect(bill).toHaveProperty('title')
      expect(typeof bill.key).toBe('string')
      expect(typeof bill.title).toBe('string')
    }
  })

  it('bill keys follow the lowercase pattern (e.g. "hb-123")', () => {
    const bills = readJson('bills.json')
    const keyPattern = /^[a-z]{2}-\d+$/
    for (const bill of bills.slice(0, 50)) {
      expect(bill.key).toMatch(keyPattern)
    }
  })
})


// lawmakers.json

describeRelease('lawmakers.json', () => {
  it('is a non-empty array', () => {
    const lawmakers = readJson('lawmakers.json')
    expect(Array.isArray(lawmakers)).toBe(true)
    expect(lawmakers.length).toBeGreaterThan(0)
  })

  it('each lawmaker has required fields', () => {
    const lawmakers = readJson('lawmakers.json')
    for (const lm of lawmakers.slice(0, 10)) {
      expect(lm).toHaveProperty('key')
      expect(lm).toHaveProperty('name')
      expect(lm).toHaveProperty('party')
      expect(lm).toHaveProperty('chamber')
    }
  })

  it('shows general, party primary and governor results on every lawmaker page', () => {
    const lawmakers = readJson('lawmakers.json')
    for (const member of lawmakers) {
      const history = member.districtElexHistory
      expect(history.gen_elex.leg.length, member.name).toBeGreaterThan(0)
      const page = join(preview.workspace, 'build-astro/lawmakers', member.key, 'index.html')
      const html = readFileSync(page, 'utf8').replaceAll('<!-- -->', '')
      expect(html, member.name).toContain(`General election vote, ${history.last_election}`)
      expect(html, member.name).toContain(`Party primary vote, ${history.last_election}`)
      expect(html, member.name).toContain('Governor vote in district, 2024')
      expect(history.pri_elex.leg.some(candidate => candidate.party === member.party)).toBe(true)
      expect(history.gen_elex.gov).toHaveLength(3)
    }
  })

  it('renders both chambers and the correct session count for Llew Jones', () => {
    const html = readFileSync(join(preview.workspace, 'build-astro/lawmakers/Llew-Jones/index.html'), 'utf8')
    expect(html).toContain('Twelfth-session Republican')
    const card = readFileSync(join(preview.workspace, 'build-astro/lawmaker-cards/Llew-Jones/index.html'), 'utf8')
    expect(card.replaceAll('<!-- -->', '')).toContain('2027 Legislature – Twelfth session')
    expect(html).toContain('Jones previously served in the Montana Senate in 2011, 2013, 2015 and 2017, as well as the House in 2005, 2007, 2009, 2019, 2021, 2023 and 2025.')
  })

  it('party values are valid', () => {
    const lawmakers = readJson('lawmakers.json')
    const validParties = new Set(['R', 'D', 'I', 'L'])
    for (const lm of lawmakers) {
      expect(validParties.has(lm.party),
        `Unexpected party "${lm.party}" for ${lm.name}`).toBe(true)
    }
  })

  it('chamber values are valid', () => {
    const lawmakers = readJson('lawmakers.json')
    const validChambers = new Set(['house', 'senate'])
    for (const lm of lawmakers) {
      expect(validChambers.has(lm.chamber),
        `Unexpected chamber "${lm.chamber}" for ${lm.name}`).toBe(true)
    }
  })
})


// committees.json

describeRelease('committees.json', () => {
  it('is a non-empty array', () => {
    const committees = readJson('committees.json')
    expect(Array.isArray(committees)).toBe(true)
    expect(committees.length).toBeGreaterThan(0)
  })

  it('each committee has required fields', () => {
    const committees = readJson('committees.json')
    for (const c of committees.slice(0, 10)) {
      expect(c).toHaveProperty('key')
      expect(c).toHaveProperty('name')
    }
  })
})


// calendar.json

describeRelease('calendar.json', () => {
  it('exists and is an object', () => {
    const cal = readJson('calendar.json')
    expect(typeof cal).toBe('object')
    expect(cal).not.toBeNull()
    expect(Array.isArray(cal)).toBe(false)
  })
})


// house.json

describeRelease('house.json', () => {
  it('exists and is an object', () => {
    const house = readJson('house.json')
    expect(typeof house).toBe('object')
    expect(house).not.toBeNull()
  })
})


// senate.json

describeRelease('senate.json', () => {
  it('exists and is an object', () => {
    const senate = readJson('senate.json')
    expect(typeof senate).toBe('object')
    expect(senate).not.toBeNull()
  })
})


// governor.json

describeRelease('governor.json', () => {
  it('exists and is an object', () => {
    const gov = readJson('governor.json')
    expect(typeof gov).toBe('object')
    expect(gov).not.toBeNull()
  })
})


// articles.json

describeRelease('articles.json', () => {
  it('is an array', () => {
    const articles = readJson('articles.json')
    expect(Array.isArray(articles)).toBe(true)
  })

  it('each article has a title and link', () => {
    const articles = readJson('articles.json')
    for (const a of articles.slice(0, 10)) {
      expect(a).toHaveProperty('title')
      expect(a).toHaveProperty('link')
      expect(typeof a.title).toBe('string')
      expect(typeof a.link).toBe('string')
    }
  })
})


// bill-categories.json

describeRelease('bill-categories.json', () => {
  it('is an array (may be empty at end of session)', () => {
    const cats = readJson('bill-categories.json')
    expect(Array.isArray(cats)).toBe(true)
  })

  it('each present category has required fields', () => {
    const cats = readJson('bill-categories.json')
    for (const c of cats.slice(0, 5)) {
      expect(c).toHaveProperty('category')
      expect(c).toHaveProperty('order')
    }
  })
})


// process-annotations.json

describeRelease('process-annotations.json', () => {
  it('is an array of annotation objects', () => {
    const annotations = readJson('process-annotations.json')
    expect(Array.isArray(annotations)).toBe(true)
    expect(annotations.length).toBeGreaterThan(0)
  })

  it('contains the howBillsMove annotation', () => {
    const annotations = readJson('process-annotations.json')
    const howBillsMove = annotations.find(a => a.key === 'howBillsMove')
    expect(howBillsMove).toBeDefined()
    expect(howBillsMove).toHaveProperty('content')
  })
})


// participation.json

describeRelease('participation.json', () => {
  it('exists and is non-null', () => {
    const p = readJson('participation.json')
    expect(p).not.toBeNull()
    expect(typeof p).toBe('object')
  })
})


// contact.json

describeRelease('contact.json', () => {
  it('exists and is non-null', () => {
    const c = readJson('contact.json')
    expect(c).not.toBeNull()
  })
})
