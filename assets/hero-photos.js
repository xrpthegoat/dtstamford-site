(() => {
  const hero = document.querySelector('.hero--avon');
  const frame = document.querySelector('.avon-image-frame');
  const first = frame?.querySelector('.avon-photo');
  const photos = [...document.querySelectorAll('picture[data-hero-photo]')]
    .filter(photo => /^[1-9]\d*$/.test(photo.dataset.heroPhoto) && Number.isSafeInteger(Number(photo.dataset.heroPhoto)))
    .sort((a, b) => Number(a.dataset.heroPhoto) - Number(b.dataset.heroPhoto));
  const controls = hero?.querySelector('.hero-photo-controls');
  const play = controls?.querySelector('.hero-photo-play');
  const next = controls?.querySelector('.hero-photo-next');
  if (!first || !photos.length || !play || !next) return;

  const reduce = matchMedia('(prefers-reduced-motion: reduce)');
  let paused = false;
  try { paused = sessionStorage.getItem('dts-hero-photos-paused') === 'true'; } catch (_) {}
  let onScreen = false;
  let firstReady = false;
  let hoveringControls = false;
  let cursor = 0;
  let pending;
  let queuedManual = false;
  let layer;
  let timer;

  const canPlay = () => firstReady && onScreen && !paused
    && !reduce.matches && !document.hidden && !hoveringControls;

  function schedule() {
    clearTimeout(timer);
    if (!pending && canPlay()) timer = setTimeout(() => changePhoto(false), 9000);
  }

  function setPaused(value) {
    paused = value;
    play.textContent = paused ? 'Play photos' : 'Pause photos';
    try { sessionStorage.setItem('dts-hero-photos-paused', String(paused)); } catch (_) {}
    schedule();
  }

  async function loadPhoto(original) {
    const candidate = original.cloneNode(true);
    candidate.removeAttribute('data-hero-photo');
    const img = candidate.querySelector('img');
    img.alt = '';
    img.loading = 'eager';
    img.fetchPriority = 'low';
    candidate.querySelectorAll('[srcset]').forEach(source => source.setAttribute('sizes', '100vw'));
    const wrapper = document.createElement('div');
    wrapper.className = 'hero-photo-layer';
    wrapper.dataset.heroLayer = original.dataset.heroPhoto;
    wrapper.setAttribute('aria-hidden', 'true');
    wrapper.append(candidate);
    frame.append(wrapper);
    try {
      await img.decode();
      return wrapper;
    } catch (error) {
      wrapper.remove();
      throw error;
    }
  }

  function fade(photo, visible) {
    if (reduce.matches) {
      photo.classList.toggle('is-visible', visible);
      return Promise.resolve();
    }
    return new Promise(resolve => {
      const finish = () => {
        clearTimeout(fallback);
        photo.removeEventListener('transitionend', onTransition);
        photo.removeEventListener('transitioncancel', onTransition);
        resolve();
      };
      const onTransition = event => {
        if (event.target === photo && event.propertyName === 'opacity') finish();
      };
      // Commit the initial opacity even if the newly appended image decoded before the next paint.
      const before = getComputedStyle(photo).opacity;
      const fallback = setTimeout(finish, 1650);
      photo.addEventListener('transitionend', onTransition);
      photo.addEventListener('transitioncancel', onTransition);
      photo.classList.toggle('is-visible', visible);
      if (before === (visible ? '1' : '0')) finish();
    });
  }

  async function changePhoto(manual) {
    if (pending) {
      if (manual && pending.fading) queuedManual = true;
      else if (manual) pending.manual = true;
      return;
    }
    clearTimeout(timer);
    pending = { manual, fading: false };
    const target = (cursor + 1) % (photos.length + 1);
    let candidate;
    try {
      if (target) candidate = await loadPhoto(photos[target - 1]);
      if (!pending.manual && !canPlay()) {
        candidate?.remove();
        return;
      }
      pending.fading = true;
      // The incoming layer paints above the still-opaque outgoing photo, or fades back to Avon.
      if (candidate) await fade(candidate, true);
      else if (layer) await fade(layer, false);
      layer?.remove();
      layer = candidate;
      cursor = target;
    } catch (_) {
      candidate?.remove();
      // Keep the visible photo and let the next request move past the failed candidate.
      cursor = target;
      queuedManual = false;
      setPaused(true);
    } finally {
      pending = undefined;
      if (queuedManual) {
        queuedManual = false;
        changePhoto(true);
      } else schedule();
    }
  }

  play.textContent = paused ? 'Play photos' : 'Pause photos';
  play.addEventListener('click', () => setPaused(!paused));
  next.addEventListener('click', () => {
    setPaused(true);
    changePhoto(true);
  });
  hero.addEventListener('focusin', event => { if (event.target !== play) setPaused(true); });
  controls.addEventListener('pointerenter', () => { hoveringControls = true; schedule(); });
  controls.addEventListener('pointerleave', () => { hoveringControls = false; schedule(); });
  document.addEventListener('visibilitychange', schedule);
  reduce.addEventListener('change', schedule);
  if ('IntersectionObserver' in window) {
    new IntersectionObserver(([entry]) => {
      onScreen = entry.isIntersecting;
      schedule();
    }, { threshold: 0.2 }).observe(hero);
  }
  first.decode().then(() => {
    firstReady = true;
    controls.classList.add('is-ready');
    schedule();
  }).catch(() => {});
})();
