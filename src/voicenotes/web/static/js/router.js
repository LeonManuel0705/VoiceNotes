const routes = [
  ['library', /^\/?$/],
  ['library', /^\/folder\/(?<folder>\d+)$/],
  ['library', /^\/tag\/(?<tag>.+)$/],
  ['library', /^\/search$/],
  ['note', /^\/note\/(?<id>\d+)$/],
  ['record', /^\/record$/],
  ['voices', /^\/voices$/],
  ['settings', /^\/settings$/],
  ['setup', /^\/setup$/],
  ['trash', /^\/trash$/],
];

function decoded(text) {
  try {
    return decodeURIComponent(text);
  } catch {
    return text;
  }
}

export function parse(hash = location.hash) {
  const [given, search = ''] = hash.replace(/^#/, '').split('?');
  const path = given || '/';
  for (const [view, pattern] of routes) {
    const match = pattern.exec(path);
    if (!match) continue;
    const params = Object.fromEntries(Object.entries(match.groups ?? {}).map(([k, v]) => [k, decoded(v)]));
    return { view, path, params, query: Object.fromEntries(new URLSearchParams(search)) };
  }
  return { view: 'library', path: '/', params: {}, query: {} };
}

export function go(path, { replace = false } = {}) {
  const target = `#${path}`;
  if (replace) {
    history.replaceState(null, '', target);
    dispatchEvent(new HashChangeEvent('hashchange'));
  } else if (location.hash === target) dispatchEvent(new HashChangeEvent('hashchange'));
  else location.hash = target;
}

export const paths = {
  library: '/',
  folder: (id) => `/folder/${id}`,
  tag: (name) => `/tag/${encodeURIComponent(name)}`,
  search: (text) => `/search?${new URLSearchParams({ q: text })}`,
  note: (id, { segment, at, find } = {}) => {
    const query = new URLSearchParams();
    if (segment !== undefined) query.set('s', segment);
    if (at !== undefined) query.set('t', (Math.ceil(at * 100) / 100).toFixed(2));
    if (find) query.set('q', find);
    return `/note/${id}${query.size ? `?${query}` : ''}`;
  },
  record: '/record',
  voices: '/voices',
  settings: '/settings',
  setup: '/setup',
  setupFor: (reason) => `/setup?for=${reason}`,
  trash: '/trash',
};
