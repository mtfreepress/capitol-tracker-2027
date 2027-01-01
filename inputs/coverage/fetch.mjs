import fs from 'fs';

const writeJson = (path, data) => {
  fs.writeFileSync(path, JSON.stringify(data, null, 2))
  console.log('JSON written to', path)
}

const session = JSON.parse(fs.readFileSync('./config/session.json', 'utf8'))
const TAG = `${session.sessionYear}-legislature`
const EXCLUDE_TAG = 'Tracker Exclude'
const QUERY_LIMIT = 100

async function getStories(cursor) {

  const stories = await fetch('https://montanafreepress.org/graphql', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      query: `
            {
            posts(after: "${cursor}",first: ${QUERY_LIMIT}, where: {tag: "${TAG}"}) {
                pageInfo {
                    hasPreviousPage
                    hasNextPage
                    startCursor
                    endCursor
                }
                nodes {
                    title
                    date
                    link
                    status
                    tags(first: 100) {
                      nodes {
                        name
                      }
                    }
                    categories(first: 100) {
                      nodes {
                        name
                      }
                    }
                    featuredImage {
                      node {
                        link
                      }
                    }
                    author {
                      node {
                        name
                      }
                    }
                    excerpt
                  }
            }
        }
        `,
    }),
  })
  if (!stories.ok) {
    throw new Error(`MTFP GraphQL request failed: ${stories.status} ${stories.statusText}`)
  }
  const json = await stories.json()
  if (!json.data?.posts) {
    throw new Error(`MTFP GraphQL response missing posts: ${JSON.stringify(json).slice(0, 500)}`)
  }

  return json.data
}

function clean(raw) {
  return {
    title: raw.title,
    date: raw.date,
    link: raw.link,
    tags: raw.tags.nodes.map(d => d.name),
    categories: raw.categories.nodes.map(d => d.name),
    featuredImage: raw.featuredImage?.node?.link ?? null,
    author: raw.author?.node?.name ?? null,
    // leave excerpt out
  }
}

async function main() {
  let stories = []
  let hasNextPage = true
  let cursor = ""
  while (hasNextPage) {
    const query = await getStories(cursor)
    stories = stories.concat(query.posts.nodes)
    cursor = query.posts.pageInfo.endCursor
    hasNextPage = query.posts.pageInfo.hasNextPage
  }
  const filtered = stories.filter(d => !d.tags.nodes.map(t => t.name).includes(EXCLUDE_TAG))
  console.log(`Found ${stories.length} MTFP stories tagged ${TAG}`)
  console.log(`Returned ${filtered.length} excluding tag ${EXCLUDE_TAG}`)
  const cleaned = filtered.map(clean)

  writeJson(session.inputFiles.articles, cleaned)
  console.log('MTFP articles fetch done\n')
}
main()
