document.addEventListener('DOMContentLoaded', () => {
  // 1. Register Service Worker silently
  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('/static/sw.js').catch(() => {});
  }

  // 2. Toggle Navigation Drawer
  const drawer = document.getElementById('iq-drawer');
  const drawerOverlay = document.getElementById('iq-drawer-overlay');
  const openBtn = document.getElementById('iq-menu-open');
  const closeBtn = document.getElementById('iq-menu-close');

  function toggleDrawer(show) {
    if (!drawer || !drawerOverlay) return;
    if (show) {
      drawerOverlay.classList.remove('hidden');
      setTimeout(() => drawer.classList.remove('-translate-x-full'), 10);
    } else {
      drawer.classList.add('-translate-x-full');
      setTimeout(() => drawerOverlay.classList.add('hidden'), 250);
    }
  }

  if (openBtn) openBtn.addEventListener('click', () => toggleDrawer(true));
  if (closeBtn) closeBtn.addEventListener('click', () => toggleDrawer(false));
  if (drawerOverlay) drawerOverlay.addEventListener('click', () => toggleDrawer(false));

  // 3. App Install Prompt (No "PWA" wording anywhere)
  let deferredPrompt = null;
  const installBtns = document.querySelectorAll('[data-install-app]');

  window.addEventListener('beforeinstallprompt', (e) => {
    e.preventDefault();
    deferredPrompt = e;
    installBtns.forEach((btn) => btn.classList.remove('hidden'));
  });

  installBtns.forEach((btn) => {
    btn.addEventListener('click', async () => {
      if (deferredPrompt) {
        deferredPrompt.prompt();
        const { outcome } = await deferredPrompt.userChoice;
        if (outcome === 'accepted') {
          window.iqToast('অ্যাপটি আপনার ফোনে ইন্সটল হচ্ছে!', 'success');
        }
        deferredPrompt = null;
      } else {
        window.iqToast('ব্রাউজার মেনু থেকে "Add to Home screen" সিলেক্ট করে অ্যাপ ইন্সটল করুন।', 'info');
      }
    });
  });
});

// Global Toast Helper
window.iqToast = function (message, type = 'info') {
  const container = document.getElementById('iq-toast-container');
  if (!container) return;

  const colors = {
    success: 'bg-sage-900 text-white border-sage-700',
    error: 'bg-red-600 text-white border-red-700',
    info: 'bg-ink-900 text-white border-ink-600'
  };

  const el = document.createElement('div');
  el.className = `px-4 py-3 rounded-2xl shadow-glass text-scale-sm font-medium border transition-all duration-300 translate-y-2 opacity-0 ${colors[type] || colors.info}`;
  el.textContent = message;
  container.appendChild(el);

  requestAnimationFrame(() => {
    el.classList.remove('translate-y-2', 'opacity-0');
  });

  setTimeout(() => {
    el.classList.add('opacity-0', 'translate-y-2');
    setTimeout(() => el.remove(), 300);
  }, 3400);
};
