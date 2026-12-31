const KEY = 'voicenotes.seen';
const LIMIT = 100;

const read = () => JSON.parse(localStorage.getItem(KEY) ?? '[]');
const write = (ids) => localStorage.setItem(KEY, JSON.stringify(ids.slice(-LIMIT)));

export const wasSeen = (id) => read().includes(id);
export const markSeen = (id) => write([...read(), id]);
export const forgetSeen = (id) => wasSeen(id) && write(read().filter((other) => other !== id));
