export function foldedVoices(note) {
  const visible = new Set(note.speakers.filter((speaker) => !speaker.hidden).map((speaker) => speaker.id));
  const complete = visible.size === note.speakers.length;
  return (speakerId) => !complete && !visible.has(speakerId);
}
