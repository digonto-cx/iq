let iqDeferredInstallPrompt = null;

window.addEventListener('beforeinstallprompt', (e) => {
  e.preventDefault();
  iqDeferredInstallPrompt = e;
});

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

  // 3. Direct App Install Trigger (No "PWA" wording anywhere)
  document.querySelectorAll('[data-install-app]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      if (window.matchMedia('(display-mode: standalone)').matches) {
        return window.iqToast('অ্যাপটি ইতোমধ্যেই আপনার ফোনে ইন্সটল করা আছে!', 'success');
      }

      if (iqDeferredInstallPrompt) {
        iqDeferredInstallPrompt.prompt();
        const { outcome } = await iqDeferredInstallPrompt.userChoice;
        if (outcome === 'accepted') {
          window.iqToast('অ্যাপটি ডাউনলোড ও ইন্সটল হচ্ছে!', 'success');
        }
        iqDeferredInstallPrompt = null;
      } else {
        // Fallback Sheet (HTTP IP টেস্ট বা iOS Safari-এর জন্য)
        const modal = document.getElementById('iq-install-guide');
        if (modal) {
          modal.classList.remove('hidden');
        } else {
          window.iqToast('ব্রাউজার মেনু (⋮) থেকে "Install app" বা "Add to Home screen" চাপুন।', 'info');
        }
      }
    });
  });
});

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
