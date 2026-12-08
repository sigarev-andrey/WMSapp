(() => {
  function updatePreview(picker) {
    const option = picker.querySelector('select').selectedOptions[0];
    const preview = picker.querySelector('[data-photo-preview]');
    const url = option?.dataset.photoUrl;
    preview.hidden = !url;
    if (url) preview.src = url;
    else preview.removeAttribute('src');
  }

  document.querySelectorAll('[data-item-photo-picker]').forEach(updatePreview);
  document.addEventListener('change', event => {
    const picker = event.target.closest('[data-item-photo-picker]');
    if (picker) updatePreview(picker);
  });
})();
