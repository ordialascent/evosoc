// "LIVE · Match 4 in 21h 43m": counts down to the next morning update, then says what is
// happening until the change lands on the site (onair.json is rebuilt on every deploy).
(function () {
  var bug = document.getElementById("onair");
  var el = bug && bug.querySelector(".when");
  if (!el || !window.fetch || !window.Intl) return;
  var cfg = null, timer = null, polled = 0;
  var HOUR = 3600e3, DAY = 24 * HOUR;

  function load() {
    polled = Date.now();
    return fetch("onair.json?t=" + polled, { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) { if (j) cfg = j; })
      .catch(function () {});
  }

  // Wall-clock fields of an instant in the show's time zone.
  function wall(ms, tz) {
    var p = {};
    new Intl.DateTimeFormat("en-US", {
      timeZone: tz, hourCycle: "h23", year: "numeric", month: "numeric",
      day: "numeric", hour: "numeric", minute: "numeric", second: "numeric"
    }).formatToParts(new Date(ms)).forEach(function (x) { p[x.type] = +x.value; });
    return p;
  }
  function offset(ms, tz) {
    var w = wall(ms, tz);
    return Date.UTC(w.year, w.month - 1, w.day, w.hour, w.minute, w.second) - Math.floor(ms / 1000) * 1000;
  }
  // The instant when the clock in tz shows y-m-d hour:00.
  function at(y, m, d, hour, tz) {
    var guess = Date.UTC(y, m - 1, d, hour);
    var t = guess - offset(guess, tz);
    return guess - offset(t, tz);
  }
  function slots(now) {
    var w = wall(now, cfg.tz);
    var today = at(w.year, w.month, w.day, cfg.hour, cfg.tz);
    var last = today <= now ? today : null, next = today > now ? today : null;
    var o = wall(today + (today <= now ? DAY : -DAY) + 6 * HOUR, cfg.tz);  // the neighbouring day
    var other = at(o.year, o.month, o.day, cfg.hour, cfg.tz);
    return { last: last || other, next: next || other };
  }
  function two(n) { return (n < 10 ? "0" : "") + n; }
  function left(ms) {
    var m = Math.ceil(ms / 60e3);
    if (m <= 1) return "a minute";
    var h = Math.floor(m / 60);
    return h ? h + "h " + two(m % 60) + "m" : m + "m";
  }

  function tick() {
    if (!cfg) return;
    var now = Date.now(), s = slots(now);
    var updated = cfg.updated ? Date.parse(cfg.updated) : null;
    var making = updated !== null && updated < s.last && now - s.last < cfg.max_hours * HOUR;
    bug.classList.toggle("making", making);
    bug.title = "The show moves on every morning at " + two(cfg.hour) + ":00 (" + cfg.tz.split("/").pop() + " time)";
    if (making) {
      el.innerHTML = '<span class="long"></span><span class="short"></span>';
      el.firstChild.textContent = cfg.now || "on air now";
      el.lastChild.textContent = cfg.now_short || cfg.now || "on air now";
      if (now - polled > 60e3) load().then(tick);
    } else {
      el.innerHTML = "";
      el.appendChild(document.createTextNode((cfg.soon || "back") + " in "));
      el.appendChild(document.createElement("b")).textContent = left(s.next - now);
    }
  }

  load().then(function () { tick(); timer = setInterval(tick, 1000); });
})();
