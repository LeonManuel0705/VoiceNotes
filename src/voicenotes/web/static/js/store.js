function createStore(initial) {
  let state = initial;
  const watchers = new Set();
  return {
    get: () => state,
    set(patch) {
      const before = state;
      state = { ...state, ...(typeof patch === 'function' ? patch(state) : patch) };
      for (const watcher of [...watchers]) watcher(state, before);
    },
    watch(keys, callback, { signal, now = true } = {}) {
      const watcher = (next, before) => {
        if (keys.some((key) => next[key] !== before[key])) callback(next, before);
      };
      watchers.add(watcher);
      signal?.addEventListener('abort', () => watchers.delete(watcher), { once: true });
      if (now) callback(state, state);
    },
  };
}

export const store = createStore({
  online: true,
  version: '',
  demo: false,
  engine: null,
  models: [],
  recording: null,
  folders: [],
  tags: [],
  settings: null,
  work: {},
  insightWork: {},
  ending: false,
});

export const modelsReady = () => store.get().models.every((model) => !model.required || model.state === 'ready');

export const folderById = (id) => store.get().folders.find((folder) => folder.id === id) ?? null;
