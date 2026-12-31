(() => {
  const theme = localStorage.getItem('voicenotes.theme');
  if (theme) document.documentElement.dataset.theme = theme;
})();
