(function () {
  const COOKIE_NAME = 'iq_device_sig';

  function getCookie(name) {
    const match = document.cookie.match(new RegExp('(^| )' + name + '=([^;]+)'));
    return match ? decodeURIComponent(match[2]) : null;
  }

  function setCookie(name, value, days) {
    const expires = new Date(Date.now() + days * 864e5).toUTCString();
    document.cookie = `${name}=${encodeURIComponent(value)}; expires=${expires}; path=/; SameSite=Lax`;
  }

  function ensureDeviceCookie() {
    let sig = getCookie(COOKIE_NAME);
    if (!sig) {
      const arr = new Uint8Array(16);
      crypto.getRandomValues(arr);
      sig = Array.from(arr, (b) => b.toString(16).padStart(2, '0')).join('');
      setCookie(COOKIE_NAME, sig, 730);
    }
    return sig;
  }

  function getWebGLFingerprint() {
    try {
      const canvas = document.createElement('canvas');
      const gl = canvas.getContext('webgl') || canvas.getContext('experimental-webgl');
      if (!gl) return 'no-webgl';
      const debugInfo = gl.getExtension('WEBGL_debug_renderer_info');
      const vendor = debugInfo ? gl.getParameter(debugInfo.UNMASKED_VENDOR_WEBGL) : '';
      const renderer = debugInfo ? gl.getParameter(debugInfo.UNMASKED_RENDERER_WEBGL) : '';
      return `${vendor}|${renderer}`;
    } catch {
      return 'webgl-err';
    }
  }

  function getCanvasHash() {
    try {
      const canvas = document.createElement('canvas');
      const ctx = canvas.getContext('2d');
      ctx.textBaseline = 'top';
      ctx.font = '14px Montserrat';
      ctx.fillText('InspireQ-DeviceGuard-2025', 2, 2);
      return canvas.toDataURL().slice(-48);
    } catch {
      return 'no-canvas';
    }
  }

  async function collectDevicePayload() {
    ensureDeviceCookie();

    let deviceModel = '';
    let platformVer = '';

    // High-Entropy Client Hints (Android Chrome-এ আসল ফোনের মডেল যেমন SM-A546E দেয়)
    if (navigator.userAgentData && navigator.userAgentData.getHighEntropyValues) {
      try {
        const hints = await navigator.userAgentData.getHighEntropyValues([
          'model',
          'platform',
          'platformVersion'
        ]);
        deviceModel = hints.model || '';
        platformVer = hints.platform ? `${hints.platform} ${hints.platformVersion || ''}`.trim() : '';
      } catch {
        // Fallback handled on server via User-Agent
      }
    }

    const screenInfo = `${screen.width}x${screen.height}x${window.devicePixelRatio || 1}`;
    const tz = Intl.DateTimeFormat().resolvedOptions().timeZone || '';
    const hardware = `${navigator.hardwareConcurrency || 0}-${navigator.deviceMemory || 0}`;
    const rawFp = `${getWebGLFingerprint()}|${getCanvasHash()}|${hardware}|${tz}|${platformVer}`;

    // SHA-256 hash of hardware fingerprint
    const encoder = new TextEncoder();
    const hashBuffer = await crypto.subtle.digest('SHA-256', encoder.encode(rawFp));
    const deviceFingerprint = Array.from(new Uint8Array(hashBuffer))
      .map((b) => b.toString(16).padStart(2, '0'))
      .join('');

    return {
      device_model: deviceModel,
      device_fingerprint: deviceFingerprint,
      screen_info: screenInfo
    };
  }

  ensureDeviceCookie();
  window.IQDevice = { collectDevicePayload };
})();
