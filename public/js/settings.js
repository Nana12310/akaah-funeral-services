document.addEventListener('DOMContentLoaded', function () {
  var root = document.documentElement;

  var modeInputs = document.querySelectorAll('input[name="themeMode"]');
  var fontRange = document.getElementById('font-size-range');
  var fontValue = document.getElementById('font-size-value');
  var swatches = document.querySelectorAll('.color-swatch');

  function applyMode(mode) {
    if (mode === 'light') {
      root.dataset.theme = 'light';
    } else if (mode === 'dark') {
      root.dataset.theme = 'dark';
    } else {
      var prefersDark =
        window.matchMedia &&
        window.matchMedia('(prefers-color-scheme: dark)').matches;
      root.dataset.theme = prefersDark ? 'dark' : 'light';
    }
    localStorage.setItem('akaah-theme-mode', mode);
  }

  function initMode() {
    var stored = localStorage.getItem('akaah-theme-mode') || 'system';
    modeInputs.forEach(function (input) {
      input.checked = input.value === stored;
      input.addEventListener('change', function () {
        if (input.checked) {
          applyMode(input.value);
        }
      });
    });
  }

  function initFontSize() {
    var stored = parseInt(localStorage.getItem('akaah-font-size'), 10);
    var size = stored && !isNaN(stored) ? stored : 16;
    if (fontRange) {
      fontRange.value = size;
      root.style.setProperty('--base-font-size', size + 'px');
      if (fontValue) fontValue.textContent = size + 'px';
      fontRange.addEventListener('input', function () {
        var val = parseInt(fontRange.value, 10);
        root.style.setProperty('--base-font-size', val + 'px');
        if (fontValue) fontValue.textContent = val + 'px';
        localStorage.setItem('akaah-font-size', String(val));
      });
    }
  }

  function setActiveSwatch(color) {
    swatches.forEach(function (sw) {
      sw.classList.toggle('active', sw.getAttribute('data-color') === color);
    });
  }

  function initAccent() {
    var stored = localStorage.getItem('akaah-accent-color') || '#6c63ff';
    root.style.setProperty('--accent-color', stored);
    setActiveSwatch(stored);

    swatches.forEach(function (sw) {
      sw.addEventListener('click', function () {
        var color = sw.getAttribute('data-color');
        root.style.setProperty('--accent-color', color);
        localStorage.setItem('akaah-accent-color', color);
        setActiveSwatch(color);
      });
    });
  }

  initMode();
  initFontSize();
  initAccent();
});
