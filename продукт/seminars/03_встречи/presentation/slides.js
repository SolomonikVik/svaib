// Листание презентации: ← → / пробел / клик, Home / End, F — во весь экран.
// Элемент с data-step="N" появляется на N-м нажатии: → сначала открывает шаги слайда, потом листает.
// В адресе — слайд и шаг: #4 или #4.3. Номер открытого шага — в data-at слайда.
(() => {
  const deck = document.getElementById('deck');
  const slides = [...deck.querySelectorAll('.slide')];
  const route = document.getElementById('s06-route');
  const scenes = [...route.querySelectorAll('[data-scene]')];
  const stops = [...route.querySelectorAll('[data-route-step]')];
  // Число шагов — по наибольшему data-step; слайд может задать его сам атрибутом data-steps
  const steps = slides.map((s) => +s.dataset.steps || Math.max(0, ...[...s.querySelectorAll('[data-step]')].map((el) => +el.dataset.step)));
  let idx = 0;
  let step = 0;

  function scale() {
    deck.style.setProperty('--s', Math.min(innerWidth / 1920, innerHeight / 1080));
  }
  function setStep(st) {
    step = Math.max(0, Math.min(steps[idx], st));
    slides[idx].querySelectorAll('[data-step]').forEach((el) => {
      const visible = +el.dataset.step <= step;
      el.classList.toggle('shown', visible);
      el.inert = !visible;
    });
    slides[idx].dataset.at = step; // визуал слайда может менять состояние на шаге: .x[data-at="4"]
    if (slides[idx] === route) {
      scenes.forEach((scene) => {
        const active = Number(scene.dataset.scene) === step;
        scene.classList.toggle('active', active);
        scene.toggleAttribute('inert', !active);
        scene.setAttribute('aria-hidden', String(!active));
      });
      stops.forEach((button) => {
        const stop = Number(button.dataset.routeStep);
        button.classList.toggle('passed', stop < step);
        if (stop === step) button.setAttribute('aria-current', 'step');
        else button.removeAttribute('aria-current');
      });
    }
    history.replaceState(null, '', '#' + (idx + 1) + (step ? '.' + step : ''));
  }
  function show(i, st = 0) {
    idx = Math.max(0, Math.min(slides.length - 1, i));
    slides.forEach((s, k) => { s.classList.toggle('is-on', k === idx); s.classList.remove('play'); });
    // .play — через кадр после показа: движение слайда стартует заново при каждом открытии
    requestAnimationFrame(() => requestAnimationFrame(() => slides[idx].classList.add('play')));
    setStep(st);
  }
  // Назад со слайда без открытых шагов — на предыдущий слайд целиком
  function next() { if (step < steps[idx]) setStep(step + 1); else if (idx < slides.length - 1) show(idx + 1); }
  function prev() { if (step > 0) setStep(step - 1); else if (idx > 0) show(idx - 1, steps[idx - 1]); }
  function fromHash() {
    const [n, st] = location.hash.slice(1).split('.').map((x) => parseInt(x, 10));
    show(Number.isFinite(n) ? n - 1 : 0, Number.isFinite(st) ? st : 0);
  }

  // Заголовок с data-fit не переносится: если строка .ln шире колонки, уменьшаем кегль через --fit
  function fitLines() {
    slides.forEach((s) => {
      const hidden = !s.classList.contains('is-on');
      if (hidden) s.style.display = 'block';
      s.querySelectorAll('[data-fit]').forEach((h) => {
        h.style.setProperty('--fit', '1');
        const room = h.parentElement.clientWidth;
        const widest = Math.max(...[...h.querySelectorAll('.ln')].map((el) => el.offsetWidth));
        if (widest > room) h.style.setProperty('--fit', (room / widest * 0.98).toFixed(3));
      });
      if (hidden) s.style.display = '';
    });
  }

  addEventListener('resize', scale);
  addEventListener('hashchange', fromHash);
  stops.forEach((button) => {
    button.addEventListener('click', () => setStep(Number(button.dataset.routeStep)));
  });
  const copyRequest = document.getElementById('copy-demo-request');
  const demoRequest = document.getElementById('demo-request');
  const copyStatus = document.getElementById('demo-copy-status');
  copyRequest.addEventListener('click', async () => {
    copyStatus.textContent = '';
    let copied = false;
    try {
      await navigator.clipboard.writeText(demoRequest.textContent.trim());
      copied = true;
    } catch {
      const selection = window.getSelection();
      const range = document.createRange();
      range.selectNodeContents(demoRequest);
      selection.removeAllRanges();
      selection.addRange(range);
      try { copied = document.execCommand('copy'); } catch { /* Текст уже выделен для ручного копирования. */ }
      if (copied) selection.removeAllRanges();
    }
    copyStatus.textContent = copied ? 'Скопировано' : 'Текст выделен. Нажмите ⌘C или Ctrl+C.';
  });
  addEventListener('keydown', (e) => {
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (e.target.closest('button') && [' ', 'Enter'].includes(e.key)) return;
    if (['ArrowRight', 'ArrowDown', 'PageDown', ' '].includes(e.key)) { e.preventDefault(); next(); }
    else if (['ArrowLeft', 'ArrowUp', 'PageUp'].includes(e.key)) { e.preventDefault(); prev(); }
    else if (e.key === 'Home') show(0);
    else if (e.key === 'End') show(slides.length - 1, steps[slides.length - 1]);
    else if (e.code === 'KeyF') {
      if (document.fullscreenElement) document.exitFullscreen();
      else document.documentElement.requestFullscreen?.().catch(() => {});
    }
  });
  addEventListener('click', (e) => {
    if (e.target.closest('button, blockquote, a')) return;
    if (e.clientX > innerWidth / 2) next();
    else prev();
  });
  let awake;
  addEventListener('pointermove', () => {
    document.body.classList.add('awake');
    clearTimeout(awake);
    awake = setTimeout(() => document.body.classList.remove('awake'), 2000);
  });

  scale();
  fromHash();
  fitLines();
  document.fonts?.ready.then(fitLines);
})();
