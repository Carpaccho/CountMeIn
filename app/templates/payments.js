const api = '/api/v1/payments/';
const alertBox = document.querySelector('[role=alert]');
const showError = text => {
  alertBox.textContent = text;
  if (text) alertBox.scrollIntoView({block: 'nearest'});
};

async function request(path, data) {
  const response = await fetch(path, data ? {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)
  } : {});
  if (response.status === 401) location.replace('/');
  if (!response.ok) throw new Error(String(response.status));
  return response.json();
}

const form = document.querySelector('#scan');
if (form) {
  const qr = form.querySelector('#qr');
  const rows = [...form.querySelectorAll('.person')];
  const hint = form.querySelector('#hint');
  const total = form.querySelector('#total');
  const merchant = form.querySelector('#merchant');
  const submit = form.querySelector('[type=submit]');
  const selected = () => rows.filter(row => row.querySelector('input').checked);
  const payload = () => ({
    qr_payload: qr.value.trim(),
    friend_ids: selected().slice(1).map(row => row.dataset.id)
  });
  let revision = 0;
  let delay;
  function refresh() {
    const current = ++revision;
    clearTimeout(delay);
    showError('');
    total.textContent = '—';
    merchant.textContent = 'К оплате';
    for (const row of rows) {
      const field = row.querySelector('.amount');
      field.hidden = field.disabled = !row.querySelector('input').checked || form.elements.mode.value === 'equal';
      row.querySelector('output').textContent = '';
    }
    hint.textContent = qr.value.trim() ? 'Рассчитываем доли…' : 'Вставьте строку или выберите пример.';
    submit.disabled = true;
    if (!qr.value.trim()) return;
    delay = setTimeout(async () => {
      try {
        const result = await request(api + 'preview', payload());
        if (revision !== current) return;
        merchant.textContent = result.merchant;
        total.textContent = result.total + ' ₽';
        hint.textContent = 'Участников: ' + result.amounts.length;
        submit.disabled = false;
        selected().forEach((row, i) => {
          const field = row.querySelector('.amount');
          if (field.disabled) row.querySelector('output').textContent = result.amounts[i] + ' ₽';
          else if (!field.dataset.edited) field.value = result.amounts[i];
        });
      } catch (error) {
        if (revision === current) hint.textContent = error.message === '422'
          ? 'Проверьте QR, валюту RUB и сумму. Каждому нужна хотя бы одна копейка.'
          : 'Расчёт недоступен. Проверьте соединение.';
      }
    }, 200);
  }
  form.querySelector('#example').onclick = () => {
    qr.value = 'countmein://pay?merchant=cafe-demo&amount=1200.00&currency=RUB&ref=order-' + crypto.getRandomValues(new Uint32Array(3)).join('-');
    refresh();
  };
  form.oninput = event => {
    if (event.target.matches('.amount')) {
      event.target.dataset.edited = 'yes';
      showError('');
    } else refresh();
  };
  form.onsubmit = async event => {
    event.preventDefault();
    if (submit.disabled) return;
    const data = payload();
    if (form.elements.mode.value === 'manual') {
      data.shares = selected().map(row => ({
        participant_id: row.dataset.id,
        amount: row.querySelector('.amount').value.trim().replace(',', '.')
      }));
    }
    submit.disabled = true;
    try {
      const payment = await request(api + 'scan', data);
      location.assign('/payments/' + payment.id);
    } catch (error) {
      const errors = {
        409: 'Этот номер заказа уже использован с другими данными. Выберите новый пример или измените ref.',
        404: 'Друг больше недоступен. Обновите страницу.',
        422: 'Проверьте QR и доли. Суммы должны быть положительными и в точности составлять сумму счёта.'
      };
      showError(errors[error.message] || 'Не удалось создать платёж. Повторите запрос.');
      submit.disabled = false;
    }
  };
  refresh();
}

const session = document.querySelector('#session');
if (session?.dataset.status === 'awaiting_confirmations') {
  const path = api + session.dataset.id;
  const rows = [...session.querySelectorAll('.person')];
  const time = session.querySelector('time');
  time.textContent = new Date(time.dateTime).toLocaleString('ru-RU');
  const end = performance.now() + Number(session.dataset.remaining) * 1000;
  const tick = () => {
    const seconds = Math.max(0, Math.ceil((end - performance.now()) / 1000));
    session.querySelector('#timer').textContent = Math.floor(seconds / 60) + ':' + String(seconds % 60).padStart(2, '0');
  };
  tick();
  setInterval(tick, 1000);
  let busy = false;
  session.onclick = async event => {
    const decision = event.target.dataset.action;
    if (!decision || busy) return;
    const row = event.target.closest('.person');
    const owner = row.dataset.owner === 'yes';
    const target = owner ? path + '/' + decision : '/api/v1/simulator/bank/' + row.dataset.operation + '/decision';
    busy = true;
    session.querySelectorAll('button').forEach(button => button.disabled = true);
    try {
      await request(target, owner ? {} : {decision});
      location.reload();
    } catch {
      busy = false;
      session.querySelectorAll('button').forEach(button => button.disabled = false);
      showError('Не удалось получить ответ. Проверьте состояние платежа.');
    }
  };
  async function poll() {
    if (!busy) {
      try {
        const payment = await request(path);
        if (!busy && (payment.status !== session.dataset.status ||
            payment.participants.some((share, i) => share.status !== rows[i].dataset.state))) {
          location.reload();
          return;
        }
      } catch {
        showError('Нет связи с сервером. Повторяем проверку…');
      }
    }
    setTimeout(poll, 2000);
  }
  setTimeout(poll, 2000);
}
