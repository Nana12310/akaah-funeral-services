document.addEventListener('DOMContentLoaded', function () {
  var yearEl = document.getElementById('year');
  if (yearEl) {
    yearEl.textContent = new Date().getFullYear();
  }

  var loader = document.getElementById('page-loader');
  function showLoader() {
    if (loader) loader.classList.remove('d-none');
  }
  function hideLoader() {
    if (loader) loader.classList.add('d-none');
  }

  document.querySelectorAll('form').forEach(function (form) {
    form.addEventListener('submit', function () {
      showLoader();
    });
  });

  window.addEventListener('pageshow', hideLoader);

  var filterButtons = document.querySelectorAll('[data-gallery-filter]');
  var galleryItems = document.querySelectorAll('.gallery-item');
  if (filterButtons.length && galleryItems.length) {
    filterButtons.forEach(function (btn) {
      btn.addEventListener('click', function () {
        var type = btn.getAttribute('data-gallery-filter');
        filterButtons.forEach(function (b) {
          b.classList.toggle('active', b === btn);
        });
        galleryItems.forEach(function (item) {
          var itemType = item.getAttribute('data-gallery-type');
          var show = type === 'all' || itemType === type;
          item.classList.toggle('d-none', !show);
        });
      });
    });
  }
});
