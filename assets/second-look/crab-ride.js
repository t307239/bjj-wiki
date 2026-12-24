(() => {
  'use strict';
  const japanese = document.documentElement.lang === 'ja';
  const cases = Array.from(document.querySelectorAll('.case'));
  let recordOpen = () => {};

  function closeAll() {
    for (const item of cases) {
      const stage = item.querySelector('.stage');
      stage.hidden = true;
      stage.replaceChildren();
    }
  }

  function openClip(item, link) {
    const target = new URL(link.href);
    const start = parseInt(target.searchParams.get('t'), 10);
    const stage = item.querySelector('.stage');
    const other = cases.find(c => c !== item);
    closeAll();

    const frame = document.createElement('iframe');
    frame.title = item.querySelector('h2').textContent + ' · ' + link.textContent;
    frame.allow = 'autoplay; encrypted-media; fullscreen; picture-in-picture';
    frame.allowFullscreen = true;
    frame.referrerPolicy = 'strict-origin-when-cross-origin';
    const src = new URL('https://www.youtube-nocookie.com/embed/' + item.dataset.video);
    src.search = new URLSearchParams({ playsinline: 1, autoplay: 1, start, end: link.dataset.end });
    frame.src = src.href;

    const bar = document.createElement('div');
    bar.className = 'bar';
    const compare = document.createElement('button');
    compare.type = 'button';
    const name = other.dataset.name;
    compare.textContent = japanese ? name + 'を見る →' : 'Watch ' + name + ' →';
    compare.onclick = () => openClip(other, other.querySelector('.watch'));

    const source = document.createElement('a');
    source.href = target.href;
    source.target = '_blank';
    source.rel = 'noopener noreferrer';
    source.textContent = japanese ? 'YouTubeで開く ↗' : 'YouTube ↗';

    const close = document.createElement('button');
    close.className = 'close';
    close.type = 'button';
    close.textContent = japanese ? '閉じる' : 'Close';
    close.onclick = () => {
      closeAll();
      link.focus({ preventScroll: true });
      link.scrollIntoView({ block: 'nearest' });
    };

    bar.append(compare, source, close);
    stage.append(frame, bar);
    stage.hidden = false;
    frame.focus({ preventScroll: true });
    // Keep the selected example and its fallback link in view on narrow screens.
    const anchor = item.offsetHeight < window.innerHeight ? item : stage;
    anchor.scrollIntoView({ block: 'nearest' });
    recordOpen(item.dataset.name);
  }

  if (!['https:', 'http:'].includes(location.protocol)) return;
  for (const item of cases) {
    for (const link of item.querySelectorAll('.watch')) {
      link.addEventListener('click', event => {
        if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        openClip(item, link);
      });
    }
  }

  // Same English-only opt-in policy as Issue 01. Players work independently.
  const params = new URLSearchParams(location.search);
  const notice = document.getElementById('usage');
  if (!notice || japanese || location.origin !== 'https://wiki.bjj-app.net' ||
      params.has('qa') || navigator.globalPrivacyControl || navigator.doNotTrack === '1') return;

  notice.hidden = false;
  document.getElementById('decline').onclick = () => { notice.hidden = true; };
  document.getElementById('allow').onclick = () => {
    if (notice.hidden) return;
    notice.hidden = true;
    const id = 'G-7LM8L3TRZM';
    const page = new URL(location.pathname, location.origin);
    const source = params.get('utm_source');
    const channels = ['x', 'instagram', 'bluesky', 'mastodon', 'threads'];
    if (channels.includes(source) && params.get('utm_medium') === 'social' &&
        params.get('utm_campaign') === 'second_look_02') {
      page.search = new URLSearchParams({
        utm_source: source, utm_medium: 'social', utm_campaign: 'second_look_02'
      });
    }

    const ref = /^https?:\/\//.test(document.referrer) ? new URL(document.referrer) : null;
    window.dataLayer = window.dataLayer || [];
    function gtag() { window.dataLayer.push(arguments); }
    gtag('consent', 'default', {
      analytics_storage: 'granted', ad_storage: 'denied',
      ad_user_data: 'denied', ad_personalization: 'denied'
    });
    gtag('js', new Date());
    gtag('config', id, {
      page_location: page.href,
      page_referrer: ref ? ref.origin + '/' : '',
      allow_google_signals: false, allow_ad_personalization_signals: false
    });

    // Each page load counts at most once per milestone. Opening a player is
    // not evidence that it loaded or the viewer watched the video.
    const opened = new Set();
    recordOpen = name => {
      if (opened.has(name)) return;
      opened.add(name);
      if (opened.size === 1) gtag('event', 'sl02_first_open');
      if (opened.size === 2) gtag('event', 'sl02_both_open');
    };

    const tag = document.createElement('script');
    tag.async = true;
    tag.src = 'https://www.googletagmanager.com/gtag/js?id=' + id;
    document.head.appendChild(tag);
  };
})();
