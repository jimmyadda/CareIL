(() => {
  const toggle = document.querySelector('.menu-toggle');
  const nav = document.getElementById('home-nav');
  const products = document.querySelector('.products-menu');
  function closeMenus() {
    products.open = false;
    nav.classList.remove('is-open');
    toggle.setAttribute('aria-expanded', 'false');
  }
  toggle.addEventListener('click', () => {
    const open = toggle.getAttribute('aria-expanded') !== 'true';
    toggle.setAttribute('aria-expanded', String(open));
    nav.classList.toggle('is-open', open);
  });
  document.addEventListener('click', event => {
    if (!products.contains(event.target)) products.open = false;
    if (!event.target.closest('.home-header')) closeMenus();
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && (products.open || nav.classList.contains('is-open'))) {
      const activeMenu = products.open ? products.querySelector('summary') : toggle;
      closeMenus();
      activeMenu.focus();
    }
  });
  nav.addEventListener('click', event => {
    if (event.target.closest('a')) closeMenus();
  });
  window.matchMedia('(min-width: 901px)').addEventListener('change', closeMenus);
})();
