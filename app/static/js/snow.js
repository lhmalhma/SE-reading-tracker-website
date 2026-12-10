// Gentle Christmas snowfall for the sign-in pages. Skipped when the user prefers reduced motion.
(function () {
  var canvas = document.getElementById('snow');
  if (!canvas || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  var ctx = canvas.getContext('2d');
  var flakes = [], w = 0, h = 0, dpr = window.devicePixelRatio || 1;

  function resize() {
    w = window.innerWidth; h = window.innerHeight;
    canvas.width = w * dpr; canvas.height = h * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    var target = Math.round(Math.min(160, w * h / 9000));
    while (flakes.length < target) flakes.push(make(true));
    flakes.length = target;
  }
  function make(anywhere) {
    return { x: Math.random() * w, y: anywhere ? Math.random() * h : -10,
             r: 0.8 + Math.random() * 2.6, vy: 0.3 + Math.random() * 0.9,
             drift: Math.random() * Math.PI * 2, a: 0.45 + Math.random() * 0.5 };
  }
  function tick() {
    ctx.clearRect(0, 0, w, h);
    for (var i = 0; i < flakes.length; i++) {
      var f = flakes[i];
      f.drift += 0.01;
      f.y += f.vy * (0.6 + f.r / 3);
      f.x += Math.sin(f.drift) * 0.4;
      if (f.y > h + 10 || f.x < -10 || f.x > w + 10) flakes[i] = f = make(false);
      ctx.beginPath();
      ctx.fillStyle = 'rgba(255,255,255,' + f.a + ')';
      ctx.arc(f.x, f.y, f.r, 0, Math.PI * 2);
      ctx.fill();
    }
    requestAnimationFrame(tick);
  }
  window.addEventListener('resize', resize);
  resize();
  tick();
})();
