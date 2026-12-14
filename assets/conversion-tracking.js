(() => {
  'use strict';

  const measurementId = 'G-FF7E5WGTTC';
  const preferenceKey = 'dts-analytics-preference';
  const disableKey = `ga-disable-${measurementId}`;
  const origin = 'https://dtstamford.com/';
  const businessNumber = '2038833399';
  let preference = readPreference();
  let tagStarted = false;

  function readPreference() {
    try {
      return localStorage.getItem(preferenceKey);
    } catch {
      return null;
    }
  }

  function setPreference(value) {
    try {
      localStorage.setItem(preferenceKey, value);
    } catch {
      // Honor the selection on this page when the browser blocks local storage.
    }
    applyPreference(value);
  }

  function applyPreference(value) {
    preference = value;
    window[disableKey] = value !== 'allow';
    if (value === 'allow') {
      startTag();
      return;
    }

    if (tagStarted) window.gtag('consent', 'update', { analytics_storage: 'denied' });
    for (const name of ['_ga', '_ga_FF7E5WGTTC']) {
      document.cookie = `${name}=; Path=/; Max-Age=0; Secure; SameSite=Lax`;
      document.cookie = `${name}=; Path=/; Domain=dtstamford.com; Max-Age=0; Secure; SameSite=Lax`;
    }
  }

  function startTag() {
    if (location.origin + '/' !== origin) return;
    if (tagStarted) {
      window.gtag('consent', 'update', { analytics_storage: 'granted' });
      return;
    }

    tagStarted = true;
    window.dataLayer = window.dataLayer || [];
    window.gtag = function gtag() {
      window.dataLayer.push(arguments);
    };
    window.gtag('consent', 'default', {
      analytics_storage: 'denied',
      ad_storage: 'denied',
      ad_user_data: 'denied',
      ad_personalization: 'denied',
    });
    window.gtag('consent', 'update', { analytics_storage: 'granted' });
    window.gtag('js', new Date());
    window.gtag('config', measurementId, {
      send_page_view: false,
      allow_google_signals: false,
      allow_ad_personalization_signals: false,
      page_location: origin,
      page_referrer: origin,
      page_title: 'Stamford Homes',
      ignore_referrer: true,
      cookie_expires: 30 * 24 * 60 * 60,
      cookie_flags: 'SameSite=Lax;Secure',
    });

    const script = document.createElement('script');
    script.async = true;
    script.src = 'https://www.googletagmanager.com/gtag/js?id=' + measurementId;
    // The script fetch must not disclose addresses or search terms from the page URL.
    script.referrerPolicy = 'origin';
    document.head.append(script);
  }

  function eventFor(link) {
    const href = link.getAttribute('href') || '';
    const showing = link.dataset.conversion === 'showing';
    if (showing && /^mailto:john@(?:dtstamford\.com|stamford-homes\.com)(?:\?|$)/i.test(href)) {
      return 'showing_request_click';
    }

    const recipient = href.match(/^(tel|sms):([^?;]+)/i);
    if (!recipient || ![businessNumber, '1' + businessNumber].includes(recipient[2].replace(/\D/g, ''))) {
      return null;
    }
    if (recipient[1].toLowerCase() === 'tel') return 'call_click';

    // Generated listing pages prefill a request to see the home. Closed listings
    // still have a general inquiry control and cannot count as showing intent.
    const status = document.querySelector('.idx-status');
    const listingShowing = status && link.classList.contains('idx-cta-text')
      && !/\b(closed|sold|leased)\b/i.test(status.textContent);
    return showing || listingShowing ? 'showing_request_click' : 'text_click';
  }

  function showChoice(invoker) {
    const existing = document.querySelector('.dts-analytics-choice');
    if (existing) {
      if (invoker) existing.querySelector('button').focus();
      return;
    }

    const choice = document.createElement('section');
    choice.className = 'dts-analytics-choice';
    choice.setAttribute('aria-label', 'Analytics privacy');
    choice.innerHTML = `
      <p><strong>Help improve Stamford Homes</strong></p>
      <p>Optional analytics counts call, text and showing-button clicks.
        <a href="/privacy-policy.html#analytics">Privacy details</a></p>
      <div class="dts-analytics-actions">
        <button type="button" data-analytics-option="deny">Decline</button>
        <button type="button" data-analytics-option="allow">Allow analytics</button>
      </div>`;
    choice.addEventListener('click', (event) => {
      const button = event.target.closest('button[data-analytics-option]');
      if (!button) return;
      setPreference(button.dataset.analyticsOption);
      choice.remove();
      if (invoker) invoker.focus();
    });
    document.body.append(choice);
    if (invoker) choice.querySelector('button').focus();
  }

  if (preference === 'allow') startTag();
  else if (preference !== 'deny') showChoice();

  document.addEventListener('click', (event) => {
    if (!(event.target instanceof Element)) return;
    const settings = event.target.closest('[data-analytics-preferences]');
    if (settings) {
      event.preventDefault();
      showChoice(settings);
      return;
    }

    if (preference !== 'allow' || !tagStarted || !event.isTrusted || event.defaultPrevented) return;
    const link = event.target.closest('a[href]');
    if (!link) return;
    const eventName = eventFor(link);
    if (eventName) window.gtag('event', eventName, { send_to: measurementId });
  }, true);

  window.addEventListener('storage', (event) => {
    if (event.key !== null && event.key !== preferenceKey) return;
    const current = readPreference();
    if (current === preference) return;

    applyPreference(current);
    if (current === 'allow' || current === 'deny') {
      document.querySelector('.dts-analytics-choice')?.remove();
    } else {
      showChoice();
    }
  });
})();
