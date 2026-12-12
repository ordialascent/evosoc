// Side-by-side replays of a match's photo-finish map. Loaded on demand.
(function () {
  "use strict";
  var PIXELS = 300, FPS = 12;  // every map is drawn about 300 pixels wide, whatever its size
  var COLORS = { centralizers: "#ff6b2c", decentralizers: "#1fd1b9" };
  var BG = [11, 10, 18], GOLD = [255, 210, 63], GREY = "#a59fb8", PILE = "#fff3c4";

  function shade(d) {
    var f = Math.min(1, d / 8);
    return "rgb(" + BG.map(function (c, i) { return Math.round(c + (GOLD[i] - c) * f); }).join(",") + ")";
  }
  var SHADES = []; for (var d = 0; d < 10; d++) SHADES.push(shade(d));

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }

  // rules 4.0: every map has its own side length (`size` in the replay; 50 before)
  function grid(rep) {
    var size = rep.size || 50;
    return { size: size, scale: Math.max(2, Math.round(PIXELS / size)) };
  }

  function draw(ctx, g, frame, color, gone) {
    var s = frame.sugar, SIZE = g.size, SCALE = g.scale, pad = SCALE >= 5 ? 1 : .5;
    for (var i = 0; i < SIZE * SIZE; i++) {
      ctx.fillStyle = SHADES[+s[i]];
      ctx.fillRect((i % SIZE) * SCALE, Math.floor(i / SIZE) * SCALE, SCALE, SCALE);
    }
    // rules 3.0: sugar lying in piles on the land, [x, y, sugar]: a cream frame, bolder when bigger
    (frame.piles || []).forEach(function (p) {
      ctx.strokeStyle = PILE;
      ctx.lineWidth = p[2] >= 50 ? 2 : 1;
      ctx.strokeRect(p[0] * SCALE + .5, p[1] * SCALE + .5, SCALE - 1, SCALE - 1);
    });
    ctx.fillStyle = color;
    frame.creatures.forEach(function (c) {
      ctx.fillRect(c[0] * SCALE + pad, c[1] * SCALE + pad, SCALE - 2 * pad, SCALE - 2 * pad);
    });
    if (gone) { ctx.fillStyle = "rgba(11,10,18,.65)"; ctx.fillRect(0, 0, SIZE * SCALE, SIZE * SCALE); }
  }

  function chart(rep, teams) {
    var NS = "http://www.w3.org/2000/svg", W = 300, H = 60;
    var pa = rep.a.series.population, pb = rep.b.series.population;
    var n = Math.max(pa.length, pb.length) || 1;
    var top = Math.max.apply(null, pa.concat(pb, [1]));
    var svg = document.createElementNS(NS, "svg");
    svg.setAttribute("viewBox", "0 0 " + W + " " + H);
    svg.setAttribute("preserveAspectRatio", "none");
    svg.setAttribute("class", "popchart");
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", "Population of both nations over time");
    function add(tag, attrs) {
      var e = document.createElementNS(NS, tag);
      for (var k in attrs) e.setAttribute(k, attrs[k]);
      svg.appendChild(e);
    }
    [["a", pa], ["b", pb]].forEach(function (p) {
      var pts = p[1].map(function (v, t) { return (W * t / n).toFixed(1) + "," + (H - H * v / top).toFixed(1); });
      // since rules 2.3 the score stops when a nation can no longer have children: grey after that
      var stop = cutoff(rep[p[0]]);
      var color = COLORS[teams[p[0]]] || GREY;
      add("polyline", { points: pts.slice(0, stop + 1).join(" "), stroke: color });
      if (stop < pts.length - 1) {
        add("polyline", { points: pts.slice(stop).join(" "), stroke: GREY, opacity: ".6" });
        var x = (W * stop / n).toFixed(1);
        add("line", { x1: x, x2: x, y1: 0, y2: H, stroke: color, "stroke-dasharray": "3 2", "class": "end" });
      }
    });
    var cursor = document.createElementNS(NS, "line");
    cursor.setAttribute("y1", 0); cursor.setAttribute("y2", H); cursor.setAttribute("class", "cursor");
    svg.appendChild(cursor);
    return { svg: svg, move: function (tick) { var x = (W * tick / n).toFixed(1); cursor.setAttribute("x1", x); cursor.setAttribute("x2", x); } };
  }

  // The last tick that counts: able to have children (rules 2.3), else alive.
  function cutoff(side) {
    return Math.max(0, (side.lasted != null ? side.survived : side.series.population.length) - 1);
  }

  function mount(box, rep) {
    var teams = { a: box.dataset.a, b: box.dataset.b };
    var names = { a: box.dataset.na, b: box.dataset.nb };
    var every = rep.every;
    var total = Math.max(rep.a.frames.length, rep.b.frames.length);
    var g = grid(rep);
    // rules 4.0 replays pack runs of equal sugar digits as digit*length,
    ["a", "b"].forEach(function (s) {
      rep[s].frames.forEach(function (f) {
        f.sugar = f.sugar.replace(/(\d)\*(\d+),/g, function (m, d, n) { return d.repeat(+n); });
      });
    });
    box.innerHTML = "";
    var screens = el("div", "screens"), panes = {};
    ["a", "b"].forEach(function (s) {
      var pane = el("figure", "screen " + teams[s]);
      var canvas = el("canvas");
      canvas.width = canvas.height = g.size * g.scale;
      canvas.setAttribute("aria-label", names[s] + ", map " + rep.map + " (" + g.size + " × " + g.size + ")");
      var cap = el("figcaption");
      var label = el("span", "who", names[s]), count = el("span", "count");
      cap.appendChild(label); cap.appendChild(count);
      pane.appendChild(canvas); pane.appendChild(cap);
      screens.appendChild(pane);
      panes[s] = { ctx: canvas.getContext("2d"), count: count };
    });
    var pop = chart(rep, teams);
    var controls = el("div", "controls");
    var btn = el("button", "play", "❚❚");
    btn.type = "button";
    btn.setAttribute("aria-label", "Pause");
    var range = el("input");
    range.type = "range"; range.min = 0; range.max = total - 1; range.value = 0;
    range.setAttribute("aria-label", "Tick");
    var tickLabel = el("span", "tick");
    controls.appendChild(btn); controls.appendChild(range); controls.appendChild(tickLabel);
    box.appendChild(screens); box.appendChild(pop.svg); box.appendChild(controls);

    var k = 0, timer = null;
    function show(i) {
      k = i; range.value = i;
      var tick = i * every;
      tickLabel.textContent = "tick " + tick.toLocaleString();
      ["a", "b"].forEach(function (s) {
        var frames = rep[s].frames, gone = i >= frames.length;
        var f = frames[Math.min(i, frames.length - 1)];
        var over = rep[s].lasted != null && tick > cutoff(rep[s]);
        draw(panes[s].ctx, g, f, over ? GREY : COLORS[teams[s]] || "#f4efe6", gone);
        var last = rep[s].lasted != null ? rep[s].lasted : rep[s].survived;
        panes[s].count.textContent = gone ? "gone at tick " + last.toLocaleString()
          : f.creatures.length.toLocaleString() + " alive" + (over ? ", can't have kids: not scored" : "")
            + (f.piles ? " · " + f.piles.reduce(function (t, p) { return t + p[2]; }, 0).toLocaleString() + " sugar in piles" : "");
      });
      pop.move(tick);
    }
    function stop() { clearInterval(timer); timer = null; btn.textContent = "▶"; btn.setAttribute("aria-label", "Play"); }
    function play() {
      if (k >= total - 1) show(0);
      btn.textContent = "❚❚"; btn.setAttribute("aria-label", "Pause");
      timer = setInterval(function () { if (k >= total - 1) stop(); else show(k + 1); }, 1000 / FPS);
    }
    btn.addEventListener("click", function () { timer ? stop() : play(); });
    range.addEventListener("input", function () { stop(); show(+range.value); });
    show(0);
    if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) stop(); else play();
  }

  function load(box) {
    if (box.dataset.loaded) return;
    box.dataset.loaded = "1";
    fetch(box.dataset.src).then(function (r) { return r.json(); })
      .then(function (rep) { mount(box, rep); })
      .catch(function () { box.querySelector(".replay-wait").textContent = "Replay unavailable"; });
  }

  // Each replay loads and starts on its own once its card comes into view.
  var boxes = document.querySelectorAll(".replay");
  if ("IntersectionObserver" in window) {
    var seen = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) { if (e.isIntersecting) { seen.unobserve(e.target); load(e.target); } });
    }, { rootMargin: "100px" });
    boxes.forEach(function (box) { seen.observe(box); });
  } else {
    boxes.forEach(load);
  }
})();
