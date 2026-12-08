(() => {
  'use strict';

  // Preserve native navigation on browsers without modal-dialog support.
  if (!window.HTMLDialogElement || !HTMLDialogElement.prototype.showModal) return;
  if (document.getElementById('wms-lockscreen')) return;

  const SLOW_AFTER = 8000;
  const TIMEOUT = 45000;
  const pending = new Map();
  const navigation = Symbol('navigation');
  const initialLoad = Symbol('initial-load');
  let slowTimer;
  let previousFocus;
  let leavingPage = false;

  const dialog = document.createElement('dialog');
  dialog.id = 'wms-lockscreen';
  dialog.className = 'wms-lockscreen';
  dialog.setAttribute('aria-labelledby', 'wms-lockscreen-title');
  dialog.setAttribute('aria-describedby', 'wms-lockscreen-description');
  dialog.innerHTML = '<div class="wms-lockscreen-content" role="status" aria-live="polite">' +
    '<div class="wms-lockscreen-spinner" aria-hidden="true"></div>' +
    '<h2 id="wms-lockscreen-title">Загружаем данные…</h2>' +
    '<p id="wms-lockscreen-description">Пожалуйста, подождите</p></div>';
  document.body.append(dialog);
  const title = dialog.querySelector('h2');
  const description = dialog.querySelector('p');

  const notice = document.createElement('div');
  notice.className = 'wms-request-notice';
  notice.hidden = true;
  notice.setAttribute('role', 'alert');
  notice.innerHTML = '<p></p><button type="button" aria-label="Закрыть сообщение">×</button>';
  document.body.append(notice);
  notice.querySelector('button').addEventListener('click', () => { notice.hidden = true; });

  const uncertainMessage = 'Ответ не получен. Операция могла выполниться. Проверьте документ перед повторной отправкой.';
  const loadingError = 'Не удалось загрузить данные. Проверьте соединение и повторите попытку.';

  function showError(mutating) {
    notice.querySelector('p').textContent = mutating ? uncertainMessage : loadingError;
    notice.hidden = false;
  }

  function unlock() {
    window.clearTimeout(slowTimer);
    document.documentElement.classList.remove('wms-request-pending');
    if (dialog.open) dialog.close();
    // A newly opened Bootstrap modal should receive focus instead of its opener.
    const modal = document.querySelector('.modal.show') || document.querySelector('.offcanvas.show');
    const focusTarget = previousFocus && (modal || previousFocus);
    if (focusTarget && focusTarget.isConnected) focusTarget.focus({ preventScroll: true });
    previousFocus = undefined;
  }

  function finish(key) {
    const request = pending.get(key);
    if (!request || leavingPage) return;
    window.clearTimeout(request.timer);
    pending.delete(key);
    if (!pending.size) unlock();
  }

  function begin(key, message, mutating = false, abort = null) {
    if (leavingPage || pending.has(key)) return;
    if (!pending.size) {
      previousFocus = document.activeElement;
      notice.hidden = true;
      document.documentElement.classList.add('wms-request-pending');
      dialog.toggleAttribute('data-page-loading', key === navigation || key === initialLoad);
      title.textContent = message;
      description.textContent = 'Пожалуйста, подождите';
      dialog.showModal();
      slowTimer = window.setTimeout(() => {
        title.textContent = 'Ожидаем ответ сервера…';
        description.textContent = 'Запрос занимает больше времени, чем обычно.';
      }, SLOW_AFTER);
    }
    const request = { mutating };
    if (key !== initialLoad) {
      request.timer = window.setTimeout(() => {
        // Native navigation has no completion event on the outgoing document.
        // Release an abandoned navigation, but never automatically repeat a write.
        try { if (abort) abort(); }
        finally {
          finish(key);
          showError(mutating);
        }
      }, TIMEOUT);
    }
    pending.set(key, request);
  }

  function clearRequestTimers() {
    for (const request of pending.values()) window.clearTimeout(request.timer);
  }

  dialog.addEventListener('cancel', (event) => { event.preventDefault(); });
  window.addEventListener('pageshow', (event) => {
    if (!event.persisted) return;
    leavingPage = false;
    clearRequestTimers();
    pending.clear();
    unlock();
    notice.hidden = true;
  });
  window.addEventListener('pagehide', () => {
    // Keep the outgoing overlay visible until the browser paints the next document.
    leavingPage = true;
    window.clearTimeout(slowTimer);
    clearRequestTimers();
  });

  if (document.readyState !== 'complete') {
    begin(initialLoad, 'Загружаем страницу…');
    window.addEventListener('load', () => finish(initialLoad), { once: true });
  }

  window.wmsLockscreen = {
    holdInitialTable() {
      if (!pending.has(initialLoad)) return;
      const key = Symbol('initial-table');
      pending.set(key, { mutating: false });
      return () => finish(key);
    },
  };

  function localURL(value) {
    try {
      const url = new URL(value, window.location.href);
      return url.origin === window.location.origin && /^https?:$/.test(url.protocol) ? url : null;
    } catch (_) { return null; }
  }

  function submitMessage(form, url, method) {
    if (form.dataset.lockMessage) return form.dataset.lockMessage;
    if (method === 'get') return 'Применяем фильтры…';
    if (/\/login\/?$/.test(url.pathname)) return 'Входим в систему…';
    if (/\/logout\/?$/.test(url.pathname)) return 'Выходим из аккаунта…';
    if (/\/delete(?:\/|-)/.test(url.pathname)) return 'Удаляем запись…';
    if (/\/releases\//.test(url.pathname)) return 'Сохраняем выдачу…';
    if (/\/supplies\//.test(url.pathname)) return 'Сохраняем поставку…';
    return 'Сохраняем изменения…';
  }

  function onSubmit(event) {
    // Run at window, after the existing per-form validation and ID conversion.
    if (event.defaultPrevented || (event.isDefaultPrevented && event.isDefaultPrevented())) return;
    const form = event.target;
    if (!(form instanceof HTMLFormElement) || form.hasAttribute('data-no-lock')) return;
    const submitter = event.submitter;
    const target = (submitter && submitter.getAttribute('formtarget')) || form.getAttribute('target');
    if (target && target !== '_self') return;
    const method = ((submitter && submitter.getAttribute('formmethod')) || form.getAttribute('method') || 'get').toLowerCase();
    if (method === 'dialog') return;
    // Named controls can shadow form.action / form.method, so read attributes.
    const url = localURL((submitter && submitter.getAttribute('formaction')) || form.getAttribute('action') || location.href);
    if (!url) return;
    if (pending.size) {
      event.preventDefault();
      return;
    }
    // Do not disable fields or submit buttons: their values must reach Django.
    begin(navigation, submitMessage(form, url, method), method !== 'get');
  }

  window.addEventListener('submit', onSubmit);
  window.addEventListener('click', (event) => {
    if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    const link = event.target.closest && event.target.closest('a[href]');
    if (!link || link.hasAttribute('download') || link.hasAttribute('data-no-lock')) return;
    if (link.target && link.target !== '_self') return;
    const href = link.getAttribute('href');
    if (!href || href.startsWith('#')) return;
    const url = localURL(href);
    if (!url || (url.hash && url.pathname === location.pathname && url.search === location.search)) return;
    if (pending.size) { event.preventDefault(); return; }
    begin(navigation, 'Загружаем страницу…');
  });

  function bindJQuery() {
    const $ = window.jQuery;
    if (!$) return;
    // jQuery .submit() triggers a synthetic event before native form.submit().
    // Native events are handled above and must not be counted twice.
    $(window).on('submit.wmsLockscreen', (event) => {
      if (!event.originalEvent) onSubmit(event);
    });
    $(document).on('ajaxSend.wmsLockscreen', (_event, xhr, options) => {
      if (options.lockScreen === false || !localURL(options.url)) return;
      const mutating = !/^(GET|HEAD)$/i.test(options.type || 'GET');
      begin(xhr, options.lockMessage || 'Загружаем данные…', mutating, () => xhr.abort('timeout'));
    });
    $(document).on('ajaxError.wmsLockscreen', (_event, xhr, _options, error) => {
      const request = pending.get(xhr);
      if (request && error !== 'abort') showError(request.mutating);
    });
    $(document).on('ajaxComplete.wmsLockscreen', (_event, xhr) => { finish(xhr); });
  }

  if (window.jQuery) {
    bindJQuery();
  } else {
    document.addEventListener('DOMContentLoaded', bindJQuery, { once: true });
  }
})();
