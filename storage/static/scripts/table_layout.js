(() => {
  const viewport = document.querySelector('.desktop-table-scroll[data-page-size]');
  if (!viewport) return;

  const pagination = viewport.parentElement.querySelector(':scope > .desktop-table-pagination');
  if (!pagination) return;
  const filterForm = viewport.parentElement.querySelector(':scope > form[data-table-filter]')
    || document.querySelector('.desktop-filter-panel form');
  let filterPageSize;
  if (filterForm) {
    filterPageSize = document.createElement('input');
    filterPageSize.type = 'hidden';
    filterPageSize.name = 'page_size';
    filterForm.append(filterPageSize);
  }

  function revealRow() {
    const row = viewport.querySelector('#current-row');
    if (!row) return;
    const scrollLeft = viewport.scrollLeft;
    row.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    viewport.scrollLeft = scrollLeft;
  }

  function rowsThatFit() {
    const header = viewport.querySelector('thead');
    const rowHeight = parseFloat(getComputedStyle(viewport, '::before').height);
    if (!header || !rowHeight || !viewport.clientHeight) return null;
    const availableHeight = Math.min(
      viewport.clientHeight,
      window.innerHeight - viewport.getBoundingClientRect().top - pagination.offsetHeight,
    ) - header.getBoundingClientRect().height;
    const totalRows = Number(viewport.dataset.totalRows);
    if (pagination.classList.contains('item-card-table-pagination') && pagination.offsetHeight
        && totalRows <= 50 && totalRows * rowHeight <= availableHeight + pagination.offsetHeight) {
      return Math.max(1, totalRows);
    }
    return Math.max(1, Math.min(50, Math.floor(availableHeight / rowHeight)));
  }

  let request;
  let resizeTimer;
  let documentLoaded = document.readyState === 'complete';
  let releaseTableLock;

  function lockTable() {
    if (!releaseTableLock) {
      releaseTableLock = window.wmsLockscreen?.hold('Загружаем таблицу…', cancelResize);
    }
  }

  function unlockTable() {
    releaseTableLock?.();
    releaseTableLock = undefined;
  }

  function cancelResize() {
    window.clearTimeout(resizeTimer);
    resizeTimer = undefined;
    request?.controller.abort();
    request = null;
    unlockTable();
  }

  async function resizePage() {
    const pageSize = rowsThatFit();
    if (!pageSize) return;
    viewport.dataset.fittedPageSize = pageSize;
    if (filterPageSize) filterPageSize.value = pageSize;

    const currentPageSize = Number(viewport.dataset.pageSize);
    const totalRows = Number(viewport.dataset.totalRows);
    if (pageSize === currentPageSize || totalRows <= Math.min(pageSize, currentPageSize)) {
      request?.controller.abort();
      request = null;
      return;
    }
    if (request?.pageSize === pageSize) return;
    request?.controller.abort();
    lockTable();

    const currentRow = viewport.querySelector('#current-row[data-row-id]');
    const rowOffset = (Number(viewport.dataset.pageNumber) - 1) * currentPageSize
      + (currentRow?.sectionRowIndex || 0);
    const url = new URL(window.location.href);
    url.searchParams.set('page_size', pageSize);
    url.searchParams.set('page', Math.floor(rowOffset / pageSize) + 1);
    const controller = new AbortController();
    request = { controller, pageSize };

    try {
      const response = await fetch(url, {
        cache: 'no-store',
        headers: {
          'X-Requested-With': 'XMLHttpRequest',
          'X-WMS-Table-Resize': '1',
        },
        signal: controller.signal,
      });
      if (!response.ok || response.redirected) return;

      const page = new DOMParser().parseFromString(await response.text(), 'text/html');
      if (controller.signal.aborted) return;
      if (rowsThatFit() !== pageSize) {
        scheduleResize();
        return;
      }

      const nextViewport = page.querySelector('.desktop-table-scroll[data-page-size]');
      const nextPagination = nextViewport?.parentElement.querySelector(':scope > .desktop-table-pagination');
      if (!nextViewport || !nextPagination) return;

      if (currentRow && !nextViewport.querySelector('#current-row')) {
        const nextRow = nextViewport.querySelector(`[data-row-id="${CSS.escape(currentRow.dataset.rowId)}"]`);
        if (nextRow) nextRow.id = 'current-row';
      }
      const scrollLeft = viewport.scrollLeft;
      viewport.replaceChildren(...nextViewport.childNodes);
      viewport.scrollTop = 0;
      viewport.scrollLeft = scrollLeft;
      pagination.replaceChildren(...nextPagination.childNodes);
      Object.assign(viewport.dataset, nextViewport.dataset);
      window.history.replaceState(window.history.state, '', url);
      revealRow();
      if (rowsThatFit() !== pageSize) scheduleResize();
    } catch {
      // The server-rendered table and links still work if resizing cannot fetch a page.
    } finally {
      if (request?.controller === controller) request = null;
    }
  }

  function scheduleResize() {
    window.clearTimeout(resizeTimer);
    resizeTimer = window.setTimeout(() => {
      resizeTimer = undefined;
      resizePage().finally(() => {
        if (documentLoaded && resizeTimer === undefined && !request) unlockTable();
      });
    }, 180);
  }

  // Cover the initial debounce and any final adjustment after assets load.
  lockTable();
  if (!documentLoaded) {
    window.addEventListener('load', () => {
      documentLoaded = true;
      scheduleResize();
    }, { once: true });
  }
  if ('ResizeObserver' in window) new ResizeObserver(scheduleResize).observe(viewport);
  window.addEventListener('resize', scheduleResize);
  window.addEventListener('pagehide', cancelResize);
  window.addEventListener('pageshow', (event) => { if (event.persisted) scheduleResize(); });
  revealRow();
  scheduleResize();
})();
