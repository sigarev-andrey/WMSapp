document.addEventListener('DOMContentLoaded', () => {
  const shell = document.querySelector('.desktop-shell');
  if (!shell) return;

  const menus = [...shell.querySelectorAll('details')];
  shell.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape') return;
    const menu = event.target.closest('details[open]');
    if (!menu) return;
    menu.open = false;
    menu.querySelector('summary').focus();
  });

  document.addEventListener('click', (event) => {
    for (const menu of menus) {
      if (menu.open && !menu.contains(event.target)) menu.open = false;
    }
  });

  if (!window.jQuery) return;
  const $ = window.jQuery;
  $(shell).on('click', '[data-report-url]', function () {
    const { reportUrl, reportModal } = this.dataset;
    const menu = this.closest('details');

    $.get(reportUrl, (data) => {
      if (menu) {
        menu.open = false;
        menu.querySelector('summary').focus();
      }
      $(document.body).append(data);
      const modal = document.getElementById(reportModal);
      if (modal) bootstrap.Modal.getOrCreateInstance(modal).show();
    });
  });
});
