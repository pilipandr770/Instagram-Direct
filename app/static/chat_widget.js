(function () {
  const mount = document.getElementById('chat-widget');
  if (!mount) return;

  const state = {
    open: false,
    history: [], // {role: 'user'|'assistant', content: string}
  };

  const launcher = document.createElement('button');
  launcher.className = 'chat-launcher';
  launcher.type = 'button';
  launcher.textContent = 'Chat';

  const panel = document.createElement('div');
  panel.className = 'chat-panel';
  panel.innerHTML = `
    <div class="chat-header">
      <div>Chatbot</div>
      <button type="button" class="chat-close" aria-label="Schließen">×</button>
    </div>
    <div class="chat-body"></div>
    <form class="chat-form">
      <input class="chat-input" name="message" placeholder="Ihre Nachricht…" autocomplete="off" />
      <button class="chat-send" type="submit">Senden</button>
    </form>
  `;

  function render() {
    panel.classList.toggle('open', state.open);
    const body = panel.querySelector('.chat-body');
    body.innerHTML = '';
    for (const msg of state.history) {
      const row = document.createElement('div');
      row.className = 'chat-msg';
      row.innerHTML = `<div class="role">${msg.role === 'user' ? 'Sie' : 'Assistent'}</div><div class="text"></div>`;
      row.querySelector('.text').textContent = msg.content;
      body.appendChild(row);
    }
    body.scrollTop = body.scrollHeight;
  }

  async function sendMessage(text) {
    state.history.push({ role: 'user', content: text });
    render();

    const res = await fetch('/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: text, history: state.history.slice(-12) }),
    });

    if (!res.ok) {
      state.history.push({ role: 'assistant', content: 'Fehler: Server antwortet nicht.' });
      render();
      return;
    }
    const data = await res.json();
    state.history.push({ role: 'assistant', content: data.response || '' });
    render();
  }

  launcher.addEventListener('click', () => {
    state.open = !state.open;
    render();
  });

  panel.querySelector('.chat-close').addEventListener('click', () => {
    state.open = false;
    render();
  });

  panel.querySelector('.chat-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const input = panel.querySelector('.chat-input');
    const text = (input.value || '').trim();
    if (!text) return;
    input.value = '';
    await sendMessage(text);
  });

  mount.appendChild(launcher);
  mount.appendChild(panel);
  render();
})();
