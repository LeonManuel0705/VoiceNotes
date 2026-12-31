class ApiError extends Error {
  constructor(code, message, status) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

const RELOADED = 'voicenotes.reloaded';

function reloadOnce() {
  if (sessionStorage.getItem(RELOADED)) return;
  sessionStorage.setItem(RELOADED, 'yes');
  location.reload();
}

async function request(method, path, body) {
  const options = { method, headers: { accept: 'application/json' } };
  if (body instanceof FormData) options.body = body;
  else if (body !== undefined) {
    options.headers['content-type'] = 'application/json';
    options.body = JSON.stringify(body);
  }
  let response;
  try {
    response = await fetch(`/api${path}`, options);
  } catch {
    throw new ApiError('offline', '', 0);
  }
  if (response.status === 204) return null;
  const data = await response.json().catch(() => null);
  if (data?.error?.code === 'key_required') reloadOnce();
  if (!response.ok) throw new ApiError(data?.error?.code ?? 'server', data?.error?.message ?? '', response.status);
  sessionStorage.removeItem(RELOADED);
  return data;
}

const get = (path) => request('GET', path);
const post = (path, body = {}) => request('POST', path, body);
const patch = (path, body) => request('PATCH', path, body);
const remove = (path) => request('DELETE', path);
const query = (values) => {
  const entries = Object.entries(values).filter(([, value]) => value !== undefined && value !== null && value !== '');
  return entries.length ? `?${new URLSearchParams(entries)}` : '';
};
const speaker = (note, id) => `/notes/${note}/speakers/${id}`;

export const api = {
  status: () => get('/status'),
  devices: async () => (await get('/devices')).devices,
  downloadModel: (id) => post(`/models/${id}/download`),

  recording: () => get('/recording'),
  startRecording: (options) => post('/recording', options),
  pauseRecording: () => post('/recording/pause'),
  resumeRecording: () => post('/recording/resume'),
  stopRecording: () => post('/recording/stop'),
  discardRecording: () => remove('/recording'),

  importFiles(files, folderId) {
    const form = new FormData();
    for (const file of files) form.append('files', file, file.name);
    if (folderId) form.append('folder_id', folderId);
    return request('POST', '/import', form);
  },

  notes: async (filter = {}) => (await get(`/notes${query(filter)}`)).notes,
  note: (id) => get(`/notes/${id}`),
  updateNote: (id, values) => patch(`/notes/${id}`, values),
  deleteNote: (id) => remove(`/notes/${id}`),
  restoreNote: (id) => post(`/notes/${id}/restore`),
  retranscribe: (id, options) => post(`/notes/${id}/retranscribe`, options),
  peaks: async (id, count) => (await get(`/notes/${id}/peaks?n=${count}`)).peaks,
  createInsights: (id) => post(`/notes/${id}/insights`),
  audioUrl: (id) => `/api/notes/${id}/audio`,
  exportUrl: (id, format, all) => `/api/notes/${id}/export${query({ format, all: all ? 1 : null })}`,

  updateSegment: (id, values) => patch(`/segments/${id}`, values),
  revertSegment: (id) => post(`/segments/${id}/revert`),

  updateSpeaker: async (note, id, values) => (await patch(speaker(note, id), values)).speakers,
  focusSpeaker: async (note, id, on) => (await post(`${speaker(note, id)}/focus`, { on })).speakers,
  mergeSpeaker: (note, id, into) => post(`${speaker(note, id)}/merge`, { into }),
  rememberSpeaker: (note, id, name) => post(`${speaker(note, id)}/remember`, { name }),

  voices: async () => (await get('/voices')).voices,
  updateVoice: (id, values) => patch(`/voices/${id}`, values),
  deleteVoice: (id) => remove(`/voices/${id}`),

  folders: async () => (await get('/folders')).folders,
  createFolder: (name, parentId) => post('/folders', { name, parent_id: parentId ?? null }),
  updateFolder: (id, values) => patch(`/folders/${id}`, values),
  deleteFolder: (id) => remove(`/folders/${id}`),
  folderExportUrl: (id, format) => `/api/folders/${id}/export${query({ format })}`,
  tags: async () => (await get('/tags')).tags,

  vocabulary: async () => (await get('/vocabulary')).vocabulary,
  addWord: (heard, written) => post('/vocabulary', { heard, written }),
  deleteWord: (id) => remove(`/vocabulary/${id}`),

  settings: () => get('/settings'),
  updateSettings: (values) => patch('/settings', values),
};
