// SPDX-License-Identifier: MIT
// The site supplies switch closures and synthetic camera pixels. The worker
// runs the frozen application and sends complete, big-endian RGB565 frames.
(() => {
  const $ = id => document.getElementById(id);
  const root = document.querySelector('[data-simulator]');
  // This page excludes the shared expression evaluator and third-party scripts.
  const menu = document.querySelector('header .menu');
  menu.setAttribute('aria-expanded', 'false');
  menu.onclick = () => {
    const hidden = $('mobile-nav').toggleAttribute('x-cloak');
    menu.setAttribute('aria-expanded', String(!hidden));
  };
  const all = selector => root.querySelectorAll(selector);
  const assets = new URL(document.currentScript.src);
  const url = name => new URL(name + assets.search, assets);
  const lcd = $('lcd').getContext('2d', {alpha: false});
  const image = lcd.createImageData(320, 240);
  const large = $('large-target');
  const keys = ['Up', 'Down', 'Left', 'Right', 'Select', '1', '2', '3'];
  let device, targets, frame = 0, seed = 0, text = 0, target = 'nothing', paused, timer;

  function display(pixels) {
    for (let i = 0, j = 0; i < pixels.length; i += 2) {
      const v = pixels[i] << 8 | pixels[i+1];
      image.data[j++] = (v >> 11) * 255 / 31;
      image.data[j++] = (v >> 5 & 63) * 255 / 63;
      image.data[j++] = (v & 31) * 255 / 31;
      image.data[j++] = 255;
    }
    lcd.putImageData(image, 0, 0);
  }

  function status(name, message) {
    $('lcd').dataset.screen = name;
    $('sim-state').textContent = message;
  }

  function stop() {
    device?.terminate();
    device = null;
    status('stopped', 'Application stopped. Restart the simulator to boot again.');
  }

  function boot(card = 0) {
    device?.terminate();
    lcd.clearRect(0, 0, 320, 240);
    status('starting', 'Starting ShieldSigner…');
    device = new Worker(url('device.js'));
    device.onerror = stop;
    device.onmessage = ({data}) => {
      if (data.stopped) return stop();
      if (data.lcd) display(data.lcd);
      if (data.screen) {
        const hint = {
          opening_splash_screen: 'Starting ShieldSigner…',
          main_menu_screen: 'Choose Scan to read the selected camera target.',
          camera: 'Simulated camera · Follow the LCD prompts. Generated seeds are predictable.'
        };
        status(data.screen, hint[data.screen] || 'Use the arrows to move and OK to select.');
      }
    };
    changeCard(card);
    present();
    $('lcd').focus({preventScroll: true});
  }

  function changeCard(kind) {
    $('card-slot').value = String(kind);
    $('eject').disabled = !kind;
    $('card-hint').textContent = kind
      ? 'Open Tools → Smartcard Tools. Reopen Tools if it was already on screen.'
      : 'Choose a virtual card to try it in Tools.';
    device.postMessage({card: kind});
  }
  $('card-slot').onchange = event => {
    changeCard(Number(event.target.value));
    $('lcd').focus({preventScroll: true});
  };
  $('eject').onclick = () => {
    changeCard(0);
    $('lcd').focus({preventScroll: true});
  };

  // Recreate desktop.sample_frame's aligned 2:1 sensor sampling. Pass pixels
  // alone, never the sample type, decoded text, or expected result.
  function present() {
    const item = targets[target][frame];
    const n = item.rows.length;
    const scale = n ? Math.floor(192 / n) : 0;
    const side = scale * n;
    const luma = new Uint8Array(320 * 240).fill(128);
    const offset = Math.floor((240-side)/2)*320 + Math.floor((320-side)/2);
    for (let y = 0; y < side; y++) {
      const row = item.rows[Math.floor(y/scale)];
      for (let x = 0; x < side; x++) {
        luma[offset + y*320 + x] = row[Math.floor(x/scale)] === '1' ? 16 : 235;
      }
    }
    device?.postMessage({luma}, [luma.buffer]);
    const captions = {
      nothing: 'No code in view. Change targets while scanning.',
      seed: (seed ? 24 : 12) + '-word test seed. Never send funds to this wallet.',
      animated: 'Testnet transaction · Frame ' + (frame + 1) + ' of ' + targets.animated.length,
      text: 'Plain text · ' + item.text
    };
    $('target-caption').textContent = captions[target];
    if (!n) return;
    for (const canvas of [$('target-qr'), $('large-qr')]) {
      if (canvas === $('large-qr') && !large.open) continue;
      canvas.width = canvas.height = side;
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = 'white';
      ctx.fillRect(0, 0, side, side);
      ctx.fillStyle = 'black';
      item.rows.forEach((row, y) => {
        for (let x = 0; x < n; x++) {
          if (row[x] === '1') ctx.fillRect(x*scale, y*scale, scale, scale);
        }
      });
    }
  }

  function advance() {
    frame = (frame + 1) % targets.animated.length;
    present();
  }

  function playback() {
    clearInterval(timer);
    $('pause').textContent = $('large-pause').textContent = paused ? 'Play' : 'Pause';
    if (target === 'animated' && !paused && !document.hidden) {
      timer = setInterval(advance, 1000 / Number($('speed').value));
    }
  }

  function choose(name) {
    target = name;
    frame = name === 'text' ? text : name === 'seed' ? seed : 0;
    for (const b of all('[data-target]')) b.setAttribute('aria-pressed', b.dataset.target === target);
    for (const b of all('[data-words]')) b.setAttribute('aria-pressed', Number(b.dataset.words) === (seed ? 24 : 12));
    for (const kind of ['seed', 'animated', 'text']) $(kind + '-controls').hidden = target !== kind;
    $('target-view').disabled = $('target-qr').hidden = name === 'nothing';
    $('empty').hidden = name !== 'nothing';
    $('large-pause').hidden = name !== 'animated';
    present();
    playback();
  }

  function shuffle() {
    text = (text + 1 + Math.floor(Math.random() * (targets.text.length - 1))) % targets.text.length;
    choose('text');
  }

  function press(code) {
    device?.postMessage({key: 1 << keys.indexOf(code)});
    $('lcd').focus({preventScroll: true});
    for (const b of all('[data-key="' + code + '"]')) {
      b.classList.add('pressed');
      setTimeout(() => b.classList.remove('pressed'), 120);
    }
  }

  for (const b of all('[data-key]')) b.onclick = () => press(b.dataset.key);
  for (const b of all('[data-target]')) b.onclick = () => {
    if (b.dataset.target === 'text') shuffle();
    else choose(b.dataset.target);
    $('lcd').focus({preventScroll: true});
  };
  for (const b of all('[data-words]')) b.onclick = () => {
    seed = b.dataset.words === '24' ? 1 : 0;
    choose('seed');
    $('lcd').focus({preventScroll: true});
  };
  $('reset').onclick = () => boot();
  $('shuffle').onclick = () => { shuffle(); $('lcd').focus({preventScroll: true}); };
  $('pause').onclick = $('large-pause').onclick = () => { paused = !paused; playback(); if (!large.open) $('lcd').focus({preventScroll: true}); };
  $('next-frame').onclick = () => { paused = true; playback(); advance(); $('lcd').focus({preventScroll: true}); };
  $('speed').onchange = () => { playback(); $('lcd').focus({preventScroll: true}); };
  large.onclose = () => $('lcd').focus({preventScroll: true});
  $('target-view').onclick = () => { large.showModal(); present(); };
  $('close-target').onclick = () => large.close();
  document.addEventListener('visibilitychange', playback);
  document.addEventListener('keydown', event => {
    if (!targets || event.ctrlKey || event.altKey || event.metaKey || large.open || event.target.matches('select, input, textarea')) return;
    const code = {ArrowUp:'Up', ArrowDown:'Down', ArrowLeft:'Left', ArrowRight:'Right',
      Enter:'Select', ' ':'Select', 1:'1', 2:'2', 3:'3'}[event.key];
    if (!code || (code === 'Select' && event.target.closest('button, summary, a'))) return;
    event.preventDefault();
    if (!event.repeat || event.key.startsWith('Arrow')) press(code);
  });
  fetch(url('samples.json')).then(r => r.json()).then(data => {
    targets = data.targets;
    paused = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    choose('nothing');
    // A guide link may select a built-in fixture on first load. Restart
    // always returns to an empty slot, as it does on an ordinary visit.
    const card = new URLSearchParams(location.search).get('card');
    boot(card === 'seedkeeper' ? 1 : card === 'satochip' ? 2 : 0);
    $('sim-load').hidden = true;
    root.querySelector('.bench').hidden = false;
  }).catch(() => {
    $('sim-load').textContent = 'The simulator could not load. Refresh to retry.';
  });
})();
