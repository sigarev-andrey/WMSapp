function addReturnQuery(form) {
  const returnQuery = document.createElement('input');
  returnQuery.type = 'hidden';
  returnQuery.name = 'return_query';
  form.append(returnQuery);

  function updateReturnQuery() {
    const params = new URLSearchParams(window.location.search);
    const table = document.querySelector('.desktop-table-scroll');
    const pageSize = table?.dataset.fittedPageSize || table?.dataset.pageSize;
    params.delete('new_row');
    if (pageSize) params.set('page_size', pageSize);
    returnQuery.value = params.toString();
  }

  updateReturnQuery();
  form.addEventListener('submit', updateReturnQuery, { capture: true });
}

$(document).ready(function () {
  $(document).on('click', '.action-button', function (e) {
    e.preventDefault();

    const $btn = $(this);
    const action = $btn.data('action'); // 'add', 'edit', 'delete'
    const url = $btn.data('url');       // ссылка на view

    if (!action || !url) {
      console.warn('Missing data-action or data-url on element:', this);
      return;
    }

    $.get(url, function (data) {
      $(document.body).append(data);
      const modal = document.getElementById(action);
      const form = modal?.querySelector('form');
      if (form && (action === 'add' || action === 'edit')) addReturnQuery(form);
      if (form && action === 'delete') form.action = url;
      if (modal) $(modal).modal('show');
    });
  });
  $(document).on('hidden.bs.modal', '.modal', function () {
    $(this).remove();
  })
});
