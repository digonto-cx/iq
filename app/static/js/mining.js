document.addEventListener('DOMContentLoaded', () => {
  // 1. Live Countdown Timers (English Numeric 00:00:00)
  const timers = document.querySelectorAll('[data-countdown]');

  function updateTimers() {
    const now = Date.now();
    timers.forEach((el) => {
      const targetStr = el.getAttribute('data-countdown');
      const target = new Date(targetStr).getTime();
      const diff = target - now;

      const claimBtnId = el.getAttribute('data-claim-btn');
      const claimBtn = claimBtnId ? document.getElementById(claimBtnId) : null;

      if (isNaN(target) || diff <= 0) {
        el.textContent = '00:00:00';
        if (claimBtn) {
          claimBtn.disabled = false;
          claimBtn.classList.remove('opacity-50', 'cursor-not-allowed');
        }
      } else {
        const hrs = String(Math.floor(diff / 3600000)).padStart(2, '0');
        const mins = String(Math.floor((diff % 3600000) / 60000)).padStart(2, '0');
        const secs = String(Math.floor((diff % 60000) / 1000)).padStart(2, '0');
        el.textContent = `${hrs}:${mins}:${secs}`;
        if (claimBtn) {
          claimBtn.disabled = true;
          claimBtn.classList.add('opacity-50', 'cursor-not-allowed');
        }
      }
    });
  }

  if (timers.length > 0) {
    updateTimers();
    setInterval(updateTimers, 1000);
  }

  // 2. Claim Mining Reward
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

        window.iqToast(`${data.amount}৳ মাইনিং বোনাস যুক্ত হয়েছে!`, 'success');
        setTimeout(() => window.location.reload(), 900);
      } catch (err) {
        window.iqToast(err.message, 'error');
        btn.disabled = false;
        btn.innerHTML = oldText;
      }
    });
  });

  // 3. Checkout Modal Logic (Payment Notice hidden if empty)
  const modal = document.getElementById('iq-checkout-modal');
  const methodSelect = document.getElementById('checkout-method-select');
  const methodNumberEl = document.getElementById('checkout-method-number');
  const methodNoticeBox = document.getElementById('checkout-method-notice-box');
  const methodNoticeText = document.getElementById('checkout-method-notice');

  window.openMiningCheckout = function (pkgId, pkgName, pkgPrice) {
    if (!modal) return;
    document.getElementById('checkout-pkg-id').value = pkgId;
    document.getElementById('checkout-pkg-name').textContent = pkgName;
    document.getElementById('checkout-pkg-price').textContent = `${pkgPrice}৳`;
    modal.classList.remove('hidden');
    if (methodSelect) methodSelect.dispatchEvent(new Event('change'));
  };

  window.closeMiningCheckout = function () {
    if (modal) modal.classList.add('hidden');
  };

  if (methodSelect) {
    methodSelect.addEventListener('change', () => {
      const opt = methodSelect.options[methodSelect.selectedIndex];
      if (!opt) return;
      const accNum = opt.getAttribute('data-number') || '';
      const accType = opt.getAttribute('data-type') || '';
      const notice = (opt.getAttribute('data-notice') || '').trim();

      methodNumberEl.textContent = `${opt.textContent.trim()} : ${accNum} (${accType})`;

      // Empty notice হলে বক্সটি দেখাবে না
      if (notice.length > 0) {
        methodNoticeText.textContent = notice;
        methodNoticeBox.classList.remove('hidden');
      } else {
        methodNoticeBox.classList.add('hidden');
      }
    });
  }
});
