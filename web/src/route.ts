import { useEffect, useState } from 'react'

// Three screens need no router library: the hash is the route, so links, Back and reload just work.
//   #/                      research: the request, the live agent graph and its pauses
//   #/brief[/market|/evidence[/<fact id>]]   the brief for the client, one tab at a time
//   #/brief/notes           how the run went, for the CSM only
const read = () => window.location.hash.replace(/^#\/?/, '').split('/').filter(Boolean)

export function useRoute(): string[] {
  const [route, setRoute] = useState(read)
  useEffect(() => {
    const onChange = () => setRoute(read())
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])
  return route
}
