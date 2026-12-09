document.addEventListener('submit', async (event) => {
  const form = event.target.closest('.favorite-form');
  if (!form) return;
  event.preventDefault();
  const button = form.querySelector('button');
  button.disabled = true;
  try {
    const response = await fetch(form.action, { method: 'POST', headers: { 'X-Requested-With': 'fetch' } });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'Не вдалося оновити улюблене.');
    button.setAttribute('aria-pressed', String(result.active));
    const labels = document.documentElement.lang === 'en'
      ? ['Remove from favorites', 'Add to favorites']
      : ['Прибрати з улюбленого', 'Додати в улюблене'];
    button.setAttribute('aria-label', result.active ? labels[0] : labels[1]);
    button.textContent = result.active ? '♥' : '♡';
  } catch (error) {
    const status = document.createElement('p');
    status.setAttribute('role', 'status');
    status.className = 'sr-only';
    status.textContent = error.message;
    form.append(status);
  } finally {
    button.disabled = false;
  }
});
