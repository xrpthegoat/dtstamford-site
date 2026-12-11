(() => {
  const hero = document.querySelector('.hero--avon');
  const frame = document.querySelector('.avon-image-frame');
  const first = frame?.querySelector('.avon-photo');
  const original = document.querySelector('#broad-street-trolley-photo picture');
  const controls = hero?.querySelector('.hero-photo-controls');
  const play = controls?.querySelector('.hero-photo-play');
  const next = controls?.querySelector('.hero-photo-next');
  if (!first || !original || !play || !next) return;

  const reduce = matchMedia('(prefers-reduced-motion: reduce)');
  let paused = false;
  try { paused = sessionStorage.getItem('dts-hero-photos-paused') === 'true'; } catch (_) {}
  let onScreen = false;
  let firstReady = false;
  let hoveringControls = false;
  let nightShowing = false;
  let pending = false;
  let layer;
  let timer;

  const canPlay = () => firstReady && onScreen && !paused
    && !reduce.matches && !document.hidden && !hoveringControls;

  function schedule() {
    clearTimeout(timer);
    if (canPlay()) timer = setTimeout(() => changePhoto(false), 9000);
  }

  function setPaused(value) {
    paused = value;
    play.textContent = paused ? 'Play photos' : 'Pause photos';
    try { sessionStorage.setItem('dts-hero-photos-paused', String(paused)); } catch (_) {}
    schedule();
  }

  async function loadTrolley() {
    if (layer) return;
    const candidate = original.cloneNode(true);
    const img = candidate.querySelector('img');
    img.alt = '';
    img.loading = 'eager';
    img.fetchPriority = 'low';
    candidate.querySelector('source')?.setAttribute('sizes', '100vw');
    const wrapper = document.createElement('div');
    wrapper.className = 'hero-trolley-layer';
    wrapper.setAttribute('aria-hidden', 'true');
    wrapper.append(candidate);
    frame.append(wrapper);
    try {
      await img.decode();
      layer = wrapper;
    } catch (error) {
      wrapper.remove();
      throw error;
    }
  }

  async function changePhoto(manual) {
    if (pending) return;
    clearTimeout(timer);
    pending = true;
    try {
      if (!nightShowing) await loadTrolley();
      if (manual || canPlay()) {
        nightShowing = !nightShowing;
        frame.classList.toggle('is-trolley-visible', nightShowing);
      }
    } catch (_) {
      setPaused(true);
    } finally {
      pending = false;
      schedule();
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
