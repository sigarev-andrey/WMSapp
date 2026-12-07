(() => {
  const root = document.documentElement;
  const paletteKey = 'wms-palette';
  const menuKey = 'wms-menu-collapsed';
  const palettes = new Set(['warm', 'graphite', 'peach', 'teal']);

  function readPreference(key) {
    try {
      return localStorage.getItem(key);
    } catch {
      return null;
    }
  }

  function writePreference(key, value) {
    try {
      localStorage.setItem(key, value);
    } catch {
      // The current page can still use the selected appearance.
    }
  }

  function applyPalette(value) {
    const palette = palettes.has(value) ? value : 'warm';
    root.dataset.palette = palette;
    root.dataset.bsTheme = palette === 'teal' ? 'dark' : 'light';
    const themeColor = document.querySelector('meta[name="theme-color"]');
    if (themeColor) {
      const sidebar = getComputedStyle(root).getPropertyValue('--ui-sidebar').trim();
      if (sidebar) themeColor.content = sidebar;
    }
    document.querySelectorAll('input[name="wms-palette"]').forEach((input) => {
      input.checked = input.value === palette;
    });
  }

  applyPalette(readPreference(paletteKey));
  root.dataset.menuCollapsed = String(readPreference(menuKey) === 'true');

  document.addEventListener('DOMContentLoaded', () => {
    applyPalette(root.dataset.palette);
    document.querySelectorAll('.theme-picker').forEach((picker) => {
      picker.addEventListener('change', (event) => {
        if (event.target.name !== 'wms-palette') return;
        applyPalette(event.target.value);
        writePreference(paletteKey, root.dataset.palette);
      });
    });

    const toggle = document.getElementById('menuToggle');
    if (!toggle) return;
    const shell = toggle.closest('.desktop-shell');

    function renderMenu(collapsed) {
      root.dataset.menuCollapsed = String(collapsed);
      toggle.setAttribute('aria-expanded', String(!collapsed));
      const label = collapsed ? 'Развернуть меню' : 'Свернуть меню';
      toggle.setAttribute('aria-label', label);
      toggle.title = label;
      shell.querySelectorAll('[data-company-mark]').forEach((mark) => {
        mark.setAttribute('aria-hidden', String(collapsed));
      });
    }

    renderMenu(root.dataset.menuCollapsed === 'true');
    toggle.addEventListener('click', () => {
      shell.classList.add('menu-motion');
      shell.querySelectorAll('.desktop-sidebar details[open]').forEach((menu) => {
        menu.open = false;
      });
      renderMenu(root.dataset.menuCollapsed !== 'true');
      writePreference(menuKey, root.dataset.menuCollapsed);
    });
  });

  window.addEventListener('storage', (event) => {
    if (event.key === paletteKey || event.key === null) {
      applyPalette(readPreference(paletteKey));
    }
  });
})();
