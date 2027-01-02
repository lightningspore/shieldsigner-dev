// SPDX-License-Identifier: MIT
// All four descriptions and direct links work as anchors without JavaScript.
(() => {
  const guide = document.querySelector('.applet-explorer');
  const picker = guide.querySelector('.applet-picker');
  const tabs = [...picker.querySelectorAll('a')];
  const panels = tabs.map(tab => document.getElementById(tab.hash.slice(1)));

  function select(index, navigate = false) {
    if (index < 0) return;
    guide.dataset.applet = tabs[index].id;
    tabs.forEach((tab, i) => {
      tab.setAttribute('aria-selected', String(i === index));
      tab.tabIndex = i === index ? 0 : -1;
      panels[i].hidden = i !== index;
    });
    if (navigate) {
      tabs[index].focus({preventScroll: true});
      history.replaceState(null, '', tabs[index].hash);
    }
  }

  picker.setAttribute('role', 'tablist');
  tabs.forEach((tab, i) => {
    // Without scripts, fragments jump to the individual article sections.
    // In tab mode, keep the selector and card visible on a direct visit.
    const key = panels[i].id;
    panels[i].id = 'panel-' + key;
    tab.id = key;
    tab.setAttribute('role', 'tab');
    tab.setAttribute('aria-controls', panels[i].id);
    panels[i].setAttribute('role', 'tabpanel');
    panels[i].setAttribute('aria-labelledby', tab.id);
    panels[i].tabIndex = 0;
    tab.addEventListener('click', event => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      select(i, true);
    });
    tab.addEventListener('keydown', event => {
      let next;
      switch (event.key) {
        case 'ArrowLeft': next = (i + tabs.length - 1) % tabs.length; break;
        case 'ArrowRight': next = (i + 1) % tabs.length; break;
        case 'Home': next = 0; break;
        case 'End': next = tabs.length - 1; break;
        case ' ': next = i; break;
        default: return;
      }
      event.preventDefault();
      select(next, true);
    });
  });
  function fromHash() {
    const index = tabs.findIndex(tab => tab.hash === location.hash);
    if (index >= 0) {
      select(index);
      tabs[index].scrollIntoView({block: 'nearest'});
    }
  }
  guide.classList.add('interactive');
  select(0);
  fromHash();
  window.addEventListener('hashchange', fromHash);

  for (const link of guide.querySelectorAll('[data-preview]')) {
    const dialog = document.getElementById(link.dataset.preview);
    if (!dialog.showModal) continue;
    const player = dialog.querySelector('video');
    link.setAttribute('aria-haspopup', 'dialog');
    link.addEventListener('click', event => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      dialog.showModal();
      if (player) {
        player.currentTime = 0;
        player.play().catch(() => { /* Native playback controls remain available. */ });
      }
    });
    dialog.addEventListener('close', () => player?.pause());
    dialog.addEventListener('click', event => {
      if (event.target === dialog) dialog.close();
    });
  }
})();
