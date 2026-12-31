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
      if (window.crypto && window.crypto.getRandomValues) {
        const arr = new Uint8Array(16);
        window.crypto.getRandomValues(arr);
        sig = Array.from(arr, (b) => b.toString(16).padStart(2, '0')).join('');
      } else {
        sig = Math.random().toString(36).slice(2) + Date.now().toString(36);
      }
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

  async function hashString(str) {
    if (window.crypto && window.crypto.subtle) {
      const encoder = new TextEncoder();
      const hashBuffer = await window.crypto.subtle.digest('SHA-256', encoder.encode(str));
      return Array.from(new Uint8Array(hashBuffer))
        .map((b) => b.toString(16).padStart(2, '0'))
        .join('');
    }
    let h1 = 0xdeadbeef, h2 = 0x41c6ce57;
    for (let i = 0; i < str.length; i++) {
      const ch = str.charCodeAt(i);
      h1 = Math.imul(h1 ^ ch, 2654435761);
      h2 = Math.imul(h2 ^ ch, 1597334677);
    }
    h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
    h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909);
    return (h2 >>> 0).toString(16).padStart(8, '0') + (h1 >>> 0).toString(16).padStart(8, '0');
  }

  async function collectDevicePayload() {
    ensureDeviceCookie();

    let deviceModel = '';
    let platformVer = '';

    if (navigator.userAgentData && navigator.userAgentData.getHighEntropyValues) {
      try {
        const hints = await navigator.userAgentData.getHighEntropyValues([
          'model',
          'platform',
          'platformVersion'
        ]);
        deviceModel = hints.model || '';
        platformVer = hints.platform ? `${hints.platform} ${hints.platformVersion || ''}`.trim() : '';
      } catch {}
    }

    const screenInfo = `${screen.width}x${screen.height}x${window.devicePixelRatio || 1}`;
    const tz = Intl.DateTimeFormat().resolvedOptions().timeZone || '';
    const hardware = `${navigator.hardwareConcurrency || 0}-${navigator.deviceMemory || 0}`;
    const rawFp = `${getWebGLFingerprint()}|${getCanvasHash()}|${hardware}|${tz}|${platformVer}`;
    const deviceFingerprint = await hashString(rawFp);

    return {
      device_model: deviceModel,
      device_fingerprint: deviceFingerprint,
      screen_info: screenInfo
    };
  }

  ensureDeviceCookie();
  window.IQDevice = { collectDevicePayload };
})();
