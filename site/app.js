(() => {
  'use strict';

  const FALLBACK_VOICES = [
    { id: 'hai-dang', name: 'Hải Đăng', gender: 'male', sample: 'hai-dang.wav' },
    { id: 'adam-bua', name: 'Adam bựa', gender: 'male', sample: 'adam-bua.wav' },
    { id: 'truc-ly', name: 'Trúc Ly', gender: 'female', sample: 'truc-ly.wav' },
    { id: 'thien-minh', name: 'Thiện Minh', gender: 'male', sample: 'thien-minh.wav' },
    { id: 'mai-anh', name: 'Mai Anh', gender: 'female', sample: 'mai-anh.wav' },
    { id: 'thuy-dung', name: 'Thùy Dung', gender: 'female', sample: 'thuy-dung.wav' },
    { id: 'thien-tam-duc', name: 'Thiền Tâm Đức', gender: 'male', sample: 'thien-tam-duc.wav' },
    { id: 'ngoc-huyen', name: 'Ngọc Huyền', gender: 'female', sample: 'ngoc-huyen.wav' },
    { id: 'quang-son', name: 'Quang Sơn', gender: 'male', sample: 'quang-son.wav' },
    { id: 'ngoc-tran', name: 'Ngọc Trân', gender: 'female', sample: 'ngoc-tran.wav' },
    { id: 'minh-duc', name: 'Minh Đức', gender: 'male', sample: 'minh-duc.wav' },
    { id: 'pham-tuyen', name: 'Phạm Tuyên', gender: 'male', sample: 'pham-tuyen.wav' },
    { id: 'thai-son', name: 'Thái Sơn', gender: 'male', sample: 'thai-son.wav' },
    { id: 'xuan-vinh', name: 'Xuân Vĩnh', gender: 'male', sample: 'xuan-vinh.wav' },
    { id: 'thanh-binh', name: 'Thanh Bình', gender: 'male', sample: 'thanh-binh.wav' },
    { id: 'ngoc-linh', name: 'Ngọc Linh', gender: 'female', sample: 'ngoc-linh.wav' },
    { id: 'doan-trang', name: 'Đoan Trang', gender: 'female', sample: 'doan-trang.wav' },
    { id: 'thuc-doan', name: 'Thục Đoan', gender: 'female', sample: 'thuc-doan.wav' },
    { id: 'minh-triet', name: 'Minh Triết', gender: 'male', sample: 'minh-triet.wav' },
    { id: 'my-duyen', name: 'Mỹ Duyên', gender: 'female', sample: 'my-duyen.wav' },
    { id: 'quynh-anh', name: 'Quỳnh Anh', gender: 'female', sample: 'quynh-anh.wav' },
    { id: 'duc-tri', name: 'Đức Trí', gender: 'male', sample: 'duc-tri.wav' },
    { id: 'kim-thanh', name: 'Kim Thanh', gender: 'female', sample: 'kim-thanh.wav' },
    { id: 'adam', name: 'Adam', gender: 'male', sample: 'adam.wav' },
    { id: 'quoc-tuan', name: 'Quốc Tuấn', gender: 'male', sample: 'quoc-tuan.wav' }
  ];

  // Mobile navigation
  const menuToggle = document.querySelector('.menu-toggle');
  const primaryNav = document.getElementById('primary-nav');

  if (menuToggle && primaryNav) {
    const closeNav = () => {
      primaryNav.classList.remove('is-open');
      menuToggle.setAttribute('aria-expanded', 'false');
    };

    menuToggle.addEventListener('click', () => {
      const expanded = menuToggle.getAttribute('aria-expanded') === 'true';
      menuToggle.setAttribute('aria-expanded', String(!expanded));
      primaryNav.classList.toggle('is-open', !expanded);
    });

    primaryNav.querySelectorAll('a').forEach((link) => {
      link.addEventListener('click', closeNav);
    });

    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape' && primaryNav.classList.contains('is-open')) {
        closeNav();
        menuToggle.focus();
      }
    });
  }

  // Interactive 25-voice audition player
  const voiceGrid = document.getElementById('voice-grid');
  const filterButtons = document.querySelectorAll('.filter-tab');
  const playerDeck = document.getElementById('player-deck');
  const playToggle = document.getElementById('play-toggle');
  const activeVoiceName = document.getElementById('active-voice-name');
  const activeVoiceGender = document.getElementById('active-voice-gender');
  const progressTrack = document.getElementById('progress-track');
  const progressFill = document.getElementById('progress-fill');
  const timeDisplay = document.getElementById('time-display');
  const playerStatus = document.getElementById('player-status');

  let voices = FALLBACK_VOICES;
  let currentFilter = 'all';
  let activeVoice = FALLBACK_VOICES[0];
  const audio = new Audio();
  audio.preload = 'metadata';

  const formatTime = (seconds) => {
    if (!Number.isFinite(seconds) || seconds < 0) return '0:00';
    const mins = Math.floor(seconds / 60);
    const secs = Math.floor(seconds % 60);
    return `${mins}:${secs < 10 ? '0' : ''}${secs}`;
  };

  const genderLabel = (voice) => {
    const base = voice.gender === 'female' ? 'Nữ' : 'Nam';
    return voice.id === 'hai-dang' ? `${base} · Mặc định` : base;
  };

  const updateDeckHeader = (voice) => {
    if (activeVoiceName) activeVoiceName.textContent = voice.name;
    if (activeVoiceGender) activeVoiceGender.textContent = genderLabel(voice);
  };

  const updateProgress = () => {
    const duration = audio.duration || 0;
    const current = audio.currentTime || 0;
    const pct = duration > 0 ? Math.min(100, (current / duration) * 100) : 0;
    if (progressFill) progressFill.style.width = `${pct}%`;
    if (progressTrack) progressTrack.setAttribute('aria-valuenow', String(Math.round(pct)));
    if (timeDisplay) timeDisplay.textContent = `${formatTime(current)} / ${formatTime(duration)}`;
  };

  const setPlayingState = (playing) => {
    if (playerDeck) playerDeck.classList.toggle('is-playing', playing);
  };

  const renderVoices = () => {
    if (!voiceGrid) return;
    const filtered = voices.filter((v) => currentFilter === 'all' || v.gender === currentFilter);
    voiceGrid.innerHTML = '';

    filtered.forEach((voice) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'voice-chip';
      if (activeVoice && voice.id === activeVoice.id) {
        btn.classList.add('is-selected');
      }
      btn.setAttribute('role', 'listitem');
      btn.dataset.voiceId = voice.id;

      const nameSpan = document.createElement('span');
      nameSpan.className = 'voice-chip-name';
      nameSpan.textContent = voice.name;

      const sexSpan = document.createElement('span');
      sexSpan.className = 'voice-chip-sex';
      sexSpan.textContent = voice.gender === 'female' ? 'Nữ' : 'Nam';

      btn.append(nameSpan, sexSpan);
      btn.addEventListener('click', () => selectAndPlayVoice(voice));
      voiceGrid.appendChild(btn);
    });
  };

  const selectVoice = (voice, shouldPlay) => {
    const isSame = activeVoice && activeVoice.id === voice.id;
    activeVoice = voice;
    updateDeckHeader(voice);
    renderVoices();
    if (playerStatus) playerStatus.textContent = '';

    const expectedSrc = `./voices/${voice.sample}`;
    if (!isSame || !audio.src.endsWith(voice.sample)) {
      audio.src = expectedSrc;
      audio.load();
      if (progressFill) progressFill.style.width = '0%';
      if (timeDisplay) timeDisplay.textContent = '0:00 / 0:00';
    }

    if (shouldPlay) {
      audio.play().catch(() => {
        setPlayingState(false);
        if (playerStatus) {
          playerStatus.textContent = `Không thể phát mẫu giọng ${voice.name}. Hãy thử lại hoặc mở qua HTTP server.`;
        }
      });
    }
  };

  const selectAndPlayVoice = (voice) => {
    if (activeVoice && activeVoice.id === voice.id && audio.src.endsWith(voice.sample)) {
      if (audio.paused) {
        audio.play().catch(() => setPlayingState(false));
      } else {
        audio.pause();
      }
      return;
    }
    selectVoice(voice, true);
  };

  if (playToggle) {
    playToggle.addEventListener('click', () => {
      if (!activeVoice) return;
      if (!audio.src) {
        selectVoice(activeVoice, true);
        return;
      }
      if (audio.paused) {
        audio.play().catch(() => setPlayingState(false));
      } else {
        audio.pause();
      }
    });
  }

  audio.addEventListener('play', () => setPlayingState(true));
  audio.addEventListener('pause', () => setPlayingState(false));
  audio.addEventListener('ended', () => {
    setPlayingState(false);
    updateProgress();
  });
  audio.addEventListener('loadedmetadata', updateProgress);
  audio.addEventListener('timeupdate', updateProgress);
  audio.addEventListener('error', () => {
    setPlayingState(false);
    if (playerStatus && activeVoice) {
      playerStatus.textContent = `Chưa tải được tệp mẫu ./voices/${activeVoice.sample}.`;
    }
  });

  if (progressTrack) {
    const seekTo = (ratio) => {
      if (!Number.isFinite(audio.duration) || audio.duration <= 0) return;
      audio.currentTime = Math.max(0, Math.min(1, ratio)) * audio.duration;
      updateProgress();
    };

    progressTrack.addEventListener('click', (event) => {
      const rect = progressTrack.getBoundingClientRect();
      if (rect.width > 0) {
        seekTo((event.clientX - rect.left) / rect.width);
      }
    });

    progressTrack.addEventListener('keydown', (event) => {
      if (!Number.isFinite(audio.duration) || audio.duration <= 0) return;
      if (event.key === 'ArrowRight') {
        event.preventDefault();
        audio.currentTime = Math.min(audio.duration, audio.currentTime + 1);
      } else if (event.key === 'ArrowLeft') {
        event.preventDefault();
        audio.currentTime = Math.max(0, audio.currentTime - 1);
      }
    });
  }

  filterButtons.forEach((btn) => {
    btn.addEventListener('click', () => {
      currentFilter = btn.dataset.filter || 'all';
      filterButtons.forEach((other) => {
        const active = other === btn;
        other.classList.toggle('is-active', active);
        other.setAttribute('aria-pressed', String(active));
      });
      renderVoices();
    });
  });

  // Load voices catalog dynamically, falling back gracefully on file://
  fetch('./voices/catalog.json')
    .then((res) => (res.ok ? res.json() : Promise.reject(new Error('HTTP error'))))
    .then((data) => {
      if (Array.isArray(data) && data.length > 0) {
        voices = data;
        activeVoice = voices[0];
        selectVoice(activeVoice, false);
      }
    })
    .catch(() => {
      selectVoice(activeVoice, false);
    });

  // Initial render immediately
  selectVoice(activeVoice, false);

  // Interactive screenshot switcher
  const screenTabs = Array.from(document.querySelectorAll('.screen-tab'));
  const screenImage = document.getElementById('screen-image');
  const screenCaption = document.getElementById('screen-caption');

  const activateScreenTab = (tab) => {
    screenTabs.forEach((other) => {
      const selected = other === tab;
      other.classList.toggle('is-active', selected);
      other.setAttribute('aria-selected', String(selected));
    });

    if (screenImage && tab.dataset.src) {
      screenImage.src = tab.dataset.src;
      screenImage.alt = tab.dataset.caption || tab.textContent;
    }
    if (screenCaption && tab.dataset.caption) {
      screenCaption.textContent = tab.dataset.caption;
    }
  };

  screenTabs.forEach((tab, index) => {
    tab.addEventListener('click', () => activateScreenTab(tab));
    tab.addEventListener('keydown', (event) => {
      if (event.key === 'ArrowRight') {
        event.preventDefault();
        const next = screenTabs[(index + 1) % screenTabs.length];
        next.focus();
        activateScreenTab(next);
      } else if (event.key === 'ArrowLeft') {
        event.preventDefault();
        const prev = screenTabs[(index - 1 + screenTabs.length) % screenTabs.length];
        prev.focus();
        activateScreenTab(prev);
      }
    });
  });
})();
