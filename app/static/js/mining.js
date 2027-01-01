document.addEventListener('DOMContentLoaded', () => {
  const timers = document.querySelectorAll('[data-countdown]');

  function updateTimers() {
    const now = Date.now();
    timers.forEach((el) => {
      const targetStr = el.getAttribute('data-countdown');
      const target = new Date(targetStr).getTime();
      const diff = target - now;

      const claimBtnId = el.getAttribute('data-claim-btn');
      const claimBtn = claimBtnId ? document.getElementById(claimBtnId) : null;
      const statusBadge = document.getElementById('mining-status-badge');
      const progressFill = document.getElementById('mining-progress-fill');

      if (isNaN(target) || diff <= 0) {
        el.textContent = '00:00:00';
        if (claimBtn) {
          claimBtn.disabled = false;
          claimBtn.classList.remove('opacity-50', 'cursor-not-allowed');
          claimBtn.classList.add('animate-pulse');
        }
        if (statusBadge) {
          statusBadge.textContent = 'ক্লেইম রেডি';
          statusBadge.className = 'px-2.5 py-0.5 rounded-pill bg-brand-green/20 text-sage-900 text-[11px] font-bold';
        }
        if (progressFill) progressFill.style.width = '100%';
      } else {
        const hrs = String(Math.floor(diff / 3600000)).padStart(2, '0');
        const mins = String(Math.floor((diff % 3600000) / 60000)).padStart(2, '0');
        const secs = String(Math.floor((diff % 60000) / 1000)).padStart(2, '0');
        el.textContent = `${hrs}:${mins}:${secs}`;

        if (claimBtn) {
          claimBtn.disabled = true;
          claimBtn.classList.add('opacity-50', 'cursor-not-allowed');
          claimBtn.classList.remove('animate-pulse');
        }
        if (statusBadge) {
          statusBadge.textContent = 'চলমান';
          statusBadge.className = 'px-2.5 py-0.5 rounded-pill bg-sage-100 text-sage-700 text-[11px] font-bold';
        }
        if (progressFill) {
          const totalMs = 8 * 3600000;
          const pct = Math.max(8, Math.min(98, Math.round(((totalMs - diff) / totalMs) * 100)));
          progressFill.style.width = `${pct}%`;
        }
      }
    });
  }

  if (timers.length > 0) {
    updateTimers();
    setInterval(updateTimers, 1000);
  }

  // Claim Mining Reward
  document.querySelectorAll('[data-claim-plan]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const planId = btn.getAttribute('data-claim-plan');
      btn.disabled = true;
      const oldText = btn.innerHTML;
      btn.innerHTML = '<span class="animate-pulse">ক্লেইম হচ্ছে...</span>';

      try {
        const res = await fetch(`/api/mining/claim/${planId}`, { method: 'POST' });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || 'ক্লেইম করা যায়নি');

        const burst = document.createElement('span');
        burst.textContent = `+${data.amount}৳`;
        burst.className = 'num font-extrabold text-brand-green text-2xl fixed left-1/2 top-1/3 -translate-x-1/2 z-50 pointer-events-none coin-burst';
        document.body.appendChild(burst);

        window.iqToast(`${data.amount}৳ মাইনিং বোনাস যুক্ত হয়েছে!`, 'success');
        setTimeout(() => window.location.reload(), 950);
      } catch (err) {
        window.iqToast(err.message, 'error');
        btn.disabled = false;
        btn.innerHTML = oldText;
      }
    });
  });

  // Checkout Modal with Payment Logo Pills + 1-Tap Copy
  const modal = document.getElementById('iq-checkout-modal');
  const methodInput = document.getElementById('checkout-method-select');
  const pmButtons = document.querySelectorAll('.checkout-pm-btn');
  const methodNumberEl = document.getElementById('checkout-method-number');
  const methodSubEl = document.getElementById('checkout-method-sub');
  const methodLogoEl = document.getElementById('checkout-method-logo');
  const methodFallbackEl = document.getElementById('checkout-method-fallback-icon');
  const methodNoticeBox = document.getElementById('checkout-method-notice-box');
  const methodNoticeText = document.getElementById('checkout-method-notice');
  const copyNumBtn = document.getElementById('checkout-copy-btn');
  let activeRawNumber = '';

  function selectPaymentMethodBtn(btn) {
    if (!btn) return;
    pmButtons.forEach((b) => {
      b.style.border = '1.5px solid #BFE0D4';
      b.style.background = '#FFFFFF';
      b.style.boxShadow = 'none';
    });
    btn.style.border = '2.5px solid #128564';
    btn.style.background = '#EEF6F3';
    btn.style.boxShadow = '0 0 0 3px rgba(16,185,129,0.16)';

    const id = btn.getAttribute('data-pm-id') || '';
    const name = btn.getAttribute('data-pm-name') || '';
    const accNum = (btn.getAttribute('data-pm-number') || '').trim();
    const accType = (btn.getAttribute('data-pm-type') || '').trim();
    const notice = (btn.getAttribute('data-pm-notice') || '').trim();
    const logo = (btn.getAttribute('data-pm-logo') || '').trim();

    if (methodInput) methodInput.value = id;
    activeRawNumber = accNum;
    if (methodNumberEl) methodNumberEl.textContent = accNum;
    if (methodSubEl) methodSubEl.textContent = `${name} • ${accType}`;
    if (copyNumBtn) copyNumBtn.textContent = 'কপি';

    if (methodLogoEl && methodFallbackEl) {
      if (logo) {
        methodLogoEl.src = logo;
        methodLogoEl.classList.remove('hidden');
        methodFallbackEl.classList.add('hidden');
      } else {
        methodLogoEl.classList.add('hidden');
        methodFallbackEl.classList.remove('hidden');
      }
    }

    if (methodNoticeBox && methodNoticeText) {
      if (notice.length > 0) {
        methodNoticeText.textContent = notice;
        methodNoticeBox.classList.remove('hidden');
      } else {
        methodNoticeBox.classList.add('hidden');
      }
    }
  }

  pmButtons.forEach((btn) => {
    btn.addEventListener('click', () => selectPaymentMethodBtn(btn));
  });

  window.openMiningCheckout = function (pkgId, pkgName, pkgPrice) {
    if (!modal) return;
    document.getElementById('checkout-pkg-id').value = pkgId;
    document.getElementById('checkout-pkg-name').textContent = pkgName;
    document.getElementById('checkout-pkg-price').textContent = `${pkgPrice}৳`;
    modal.classList.remove('hidden');
    if (pmButtons.length > 0) selectPaymentMethodBtn(pmButtons[0]);
  };

  window.closeMiningCheckout = function () {
    if (modal) modal.classList.add('hidden');
  };

  if (copyNumBtn) {
    copyNumBtn.addEventListener('click', async () => {
      if (!activeRawNumber) return;
      try {
        await navigator.clipboard.writeText(activeRawNumber);
      } catch {
        const temp = document.createElement('textarea');
        temp.value = activeRawNumber;
        document.body.appendChild(temp);
        temp.select();
        document.execCommand('copy');
        temp.remove();
      }
      copyNumBtn.textContent = 'কপিড ✓';
      window.iqToast(`নম্বর কপি হয়েছে: ${activeRawNumber}`, 'success');
      setTimeout(() => (copyNumBtn.textContent = 'কপি'), 2000);
    });
  }
});
