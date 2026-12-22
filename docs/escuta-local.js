(() => {
  const movie = document.getElementById('biblioteca');
  const record = document.querySelector('#cortes .record');
  const audio = new Audio();
  const start = record.querySelector('.start');
  const cursor = record.querySelector('.timeplot b');
  const output = record.querySelector('output');
  const end = Number(record.dataset.b);
  const pad = n => String(n).padStart(2, '0');
  let frame;
  function show() {
    const t = Math.min(end, audio.currentTime);
    const seconds = 144 + Math.floor(t);
    cursor.style.left = (100 * t / end) + '%';
    output.textContent = t >= end ? '04:13,5' : pad(Math.floor(seconds / 60)) + ':' + pad(seconds % 60);
    if (t >= end || audio.ended) stop();
    else if (!audio.paused) frame = requestAnimationFrame(show);
  }
  function stop() {
    cancelAnimationFrame(frame);
    audio.pause();
    start.textContent = '▶ Ouvir trecho';
  }
  function play(from) {
    stop();
    movie.pause();
    if (!audio.src) {
      audio.defaultPlaybackRate = 1.5;
      audio.src = movie.src;
    }
    audio.playbackRate = 1.5;
    audio.currentTime = Number(from);
    start.textContent = '■ Parar';
    audio.play().then(show).catch(error => {
      if (error.name === 'AbortError') return;
      stop();
      output.textContent = 'Áudio local indisponível';
    });
  }
  start.onclick = () => audio.paused ? play(record.dataset.a) : stop();
  for (const jump of record.querySelectorAll('[data-skip]')) {
    jump.onclick = () => play(jump.dataset.skip);
  }
  audio.ontimeupdate = () => { if (audio.currentTime >= end) show(); };
  audio.onended = show;
  movie.addEventListener('play', stop);
  window.addEventListener('pagehide', stop);
})();
