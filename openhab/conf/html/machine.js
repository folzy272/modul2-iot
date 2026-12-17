"use strict";
const el = (id) => document.getElementById(id);
const all = (q) => Array.from(document.querySelectorAll(q));
const show = (id, value) => (el(id).textContent = value || "—");
const finite = (v) => v !== null && v !== "" && Number.isFinite(Number(v));
const fmt = (v, digits = 1) => (finite(v) ? Number(v).toFixed(digits).replace(".", ",") : "—");
const time = (v) => new Date(v).toLocaleTimeString("uk-UA", { timeZone: "Europe/Kyiv", hour12: false });
const usable = (value) => value && !["NULL", "UNDEF"].includes(value);
const rawNames = ["Vibration", "VMin", "VAvg", "VMax"];
const titles = {
  overview: "Моніторинг верстата",
  analysis: "Вібрація та прогноз",
  logistics: "Навантажувач і геозона",
  control: "Перевірка системи",
};
let data = {},
  historyData = {},
  span = 10,
  tab = "overview",
  live = false,
  toastTimer;
function toast(msg) {
  show("toast", msg);
  el("toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (el("toast").hidden = true), 2700);
}
function switchTab(name) {
  tab = name;
  el("deck").className = "deck " + tab;
  show("heading", titles[tab]);
  all("[data-tab]").forEach((b) => b.classList.toggle("selected", b.dataset.tab === tab));
  draw();
}
all("[data-tab]").forEach((b) => (b.onclick = () => switchTab(b.dataset.tab)));
all("[data-span]").forEach(
  (b) =>
    (b.onclick = () => {
      span = Number(b.dataset.span);
      all("[data-span]").forEach((n) => n.classList.toggle("active", n === b));
      draw();
    }),
);
async function request(path, opt = {}) {
  const res = await fetch("/rest/" + path, {
    cache: "no-store",
    signal: AbortSignal.timeout(5000),
    ...opt,
  });
  if (!res.ok) throw Error("HTTP " + res.status);
  return res;
}
async function send(item, command) {
  if (!live) return toast("Немає зв’язку з openHAB");
  try {
    await request("items/" + item, {
      method: "POST",
      headers: { "Content-Type": "text/plain" },
      body: command,
    });
    toast("Команду передано в openHAB");
    setTimeout(loadItems, 450);
  } catch (e) {
    toast("Команда не пройшла. " + e.message);
  }
}
all("[data-cmd]").forEach((b) => (b.onclick = () => send(b.dataset.cmd, b.dataset.val)));
el("lamp").onclick = () => send("SignalLamp", data.SignalLamp === "ON" ? "OFF" : "ON");
function paint() {
  const d = data,
    gps = d.TrackerOnline === "ON" && usable(d.Forklift) && finite(d.Distance);
  const warm = d.BaselineReady === "ON",
    alarm = d.Alarm === "ON",
    lamp = d.SignalLamp === "ON";
  const ok =
    d.MachineOnline === "ON" &&
    d.AnalysisOnline === "ON" &&
    finite(d.SampleTime) &&
    d.Quality !== "Немає даних";
  const good = ok && d.Quality === "Дані коректні";
  all("[data-key]").forEach((n) => {
    const v = d[n.dataset.key];
    n.textContent = n.dataset.f ? fmt(v, +n.dataset.f) : usable(v) ? v : "—";
  });
  show("online", !ok ? "Немає нових вимірів" : !good ? d.Quality : alarm ? "Тривога" : "Дані надходять");
  el("online").className = "chip" + (!ok || alarm ? " bad" : !good ? " warn" : "");
  el("vStatus").closest("article").classList.toggle("alert", alarm);
  show("clock", time(Date.now()));
  show(
    "zline",
    !ok
      ? "Останній коректний вимір"
      : warm
        ? "z = " + fmt(d.ZScore, 2) + "  /  межа ±3"
        : "Збір базових вимірів",
  );
  show("tline", "Середнє за годину  " + fmt(d.TAvg) + " °C");
  const eta = !ok ? "Немає даних" : usable(d.TimeLeft) ? d.TimeLeft.replace(".", ",") : "—";
  show("eta", eta);
  el("eta").classList.toggle("long", eta.length > 9);
  show(
    "rate",
    ok && warm
      ? "Тренд  " + (+d.VSlope > 0 ? "+" : "") + fmt(d.VSlope, 3) + " мм/с за хв"
      : "Поріг  " + fmt(d.VLimit) + " мм/с",
  );
  show("gpshead", gps ? (d.MachineReady === "ON" ? "У зоні" : "Поза зоною") : "Немає GPS");
  show("zone", usable(d.ZoneStatus) ? d.ZoneStatus : "Очікування координат");
  show("link", gps ? "GPS активний" : "Немає GPS");
  el("link").className = "chip" + (gps ? "" : " bad");
  show("distance", gps ? fmt(d.Distance, 1) + " м до центру" : "Відстань невідома");
  show("coord", gps ? d.Forklift.split(",").slice(0, 2).join(", ") : "—");
  show("ready", d.MachineReady === "ON" ? "Готовий" : "Очікування");
  show("gpsmode", gps ? { IN: "У зоні", OUT: "Ззовні", AUTO: "За маршрутом" }[d.GpsMode] : "—");
  all('[data-cmd="Route"]').forEach((b) => {
    b.classList.toggle("active", gps && b.dataset.val === d.GpsMode);
    b.disabled = d.TrackerOnline !== "ON";
  });
  const marker = el("truck");
  if (gps) {
    const [lat, lon] = d.Forklift.split(",").map(Number),
      x = 225 + (lon - 30.52) * 111195 * Math.cos((50.45 * Math.PI) / 180),
      y = 113 - (lat - 50.45) * 111195;
    marker.setAttribute("transform", "translate(" + x + " " + y + ")");
  }
  marker.setAttribute("visibility", gps ? "visible" : "hidden");
  show("count", (finite(d.SampleCount) ? d.SampleCount : "—") + " вимірів");
  show("limitLine", "Поріг " + fmt(d.VLimit));
  show("source", d.MachineOnline === "ON" ? "На зв’язку" : "Немає зв’язку");
  show("processor", d.AnalysisOnline === "ON" ? "Активна" : "Неактивна");
  show("mode", { NORMAL: "Звичайний режим", RAMP: "Зростання", GAP: "Пауза" }[d.RunMode]);
  show("zs", warm ? "z = " + fmt(d.ZScore, 2) : "Збір даних");
  show("alarm", alarm ? "Активна" : "Відсутня");
  el("alarm").classList.toggle("hot", alarm);
  el("lamp").disabled = d.MachineOnline !== "ON";
  el("lamp").setAttribute("aria-checked", String(lamp));
  el("bulb").classList.toggle("lit", lamp);
  show(
    "lampText",
    d.MachineOnline !== "ON" || !usable(d.SignalLamp)
      ? "Немає підтвердження"
      : lamp
        ? "Увімкнено"
        : "Вимкнено",
  );
  show("alarmtitle", alarm ? "Активна тривога" : "Остання тривога");
  el("alarmtitle").classList.toggle("hot", alarm);
  show("alarmtext", usable(d.LastAlert) ? d.LastAlert : "Тривог ще не було");
  show(
    "sync",
    finite(d.SampleTime)
      ? "Час виміру за Києвом  " + time(+d.SampleTime * 1000)
      : "Очікування першого виміру",
  );
}
let pending = false;
async function loadItems() {
  if (pending) return;
  pending = true;
  try {
    const items = await (await request("items?recursive=false&fields=name,state")).json();
    data = Object.fromEntries(items.map((i) => [i.name, i.state]));
    if (!("Vibration" in data)) throw Error("Очікування конфігурації");
    live = true;
    el("error").hidden = true;
    paint();
  } catch (e) {
    live = false;
    el("error").hidden = false;
    show("online", "Без зв’язку");
    el("online").className = "chip bad";
    show(
      "error",
      "Немає даних від openHAB. " +
        e.message +
        ". Перевірте запуск сервісів та вхід у систему. Показано останній відомий стан.",
    );
  } finally {
    pending = false;
  }
}
async function loadHistory() {
  const start = encodeURIComponent(new Date(Date.now() - 3600000).toISOString());
  try {
    await Promise.all(
      rawNames.map(async (k) => {
        const r = await (
          await request("persistence/items/" + k + "?serviceId=rrd4j&starttime=" + start)
        ).json();
        historyData[k] = (r.data || [])
          .filter((p) => finite(p.state))
          .map((p) => [Number(p.time), Number(p.state)]);
      }),
    );
    draw();
  } catch (e) {
    show("sync", "Історія rrd4j недоступна");
  }
}
function chart(id, names, colors, threshold) {
  const svg = el(id),
    w = svg.clientWidth,
    h = svg.clientHeight;
  if (!w) return;
  const right = w - 18,
    left = 34,
    top = 15,
    bottom = h - 25,
    end = Date.now(),
    start = end - span * 60000;
  const series = names.map((k) => (historyData[k] || []).filter(([t]) => t >= start && t <= end));
  const numbers = series.flat().map((p) => p[1]);
  if (!numbers.length) {
    svg.innerHTML = '<text x="50%" y="50%" text-anchor="middle">Очікування архіву rrd4j…</text>';
    return;
  }
  const low = Math.min(...numbers, threshold || Infinity),
    high = Math.max(...numbers, threshold || 0);
  const step = Math.max(0.1, Math.ceil((((high - low) * 1.15) / 4) * 10) / 10);
  const min = Math.max(0, Math.floor((low - (4 * step - high + low) / 2) * 10) / 10);
  const max = min + 4 * step;
  const x = (t) => left + ((t - start) / (end - start)) * (right - left),
    y = (v) => bottom - ((v - min) / (max - min)) * (bottom - top);
  let s = "";
  for (let i = 0; i <= 4; i++) {
    const v = min + step * i,
      yy = y(v);
    s +=
      '<path stroke="#dfe6ec" d="M' +
      left +
      " " +
      yy +
      "H" +
      right +
      '"/><text x="' +
      (left - 7) +
      '" y="' +
      (yy + 4) +
      '" text-anchor="end">' +
      fmt(v) +
      "</text>";
  }
  const n = w > 510 ? 5 : 3;
  for (let i = 0; i <= n; i++) {
    const t = start + ((end - start) * i) / n;
    s +=
      '<text x="' +
      x(t) +
      '" y="' +
      (h - 5) +
      '" text-anchor="middle">' +
      time(t).slice(0, span === 2 ? 8 : 5) +
      "</text>";
  }
  if (threshold && threshold >= min && threshold <= max)
    s +=
      '<path d="M' +
      left +
      " " +
      y(threshold) +
      "H" +
      right +
      '" stroke="#d25757" stroke-width="1.7" stroke-dasharray="6 5"/>';
  series.forEach((points, j) => {
    let d = "",
      prev = 0;
    for (const [t, v] of points) {
      d += (t - prev > 8500 ? "M" : "L") + x(t).toFixed(1) + " " + y(v).toFixed(1) + " ";
      prev = t;
      if (threshold && v >= threshold)
        s += '<circle cx="' + x(t) + '" cy="' + y(v) + '" r="4.5" fill="#d74843"/>';
    }
    s +=
      '<path d="' +
      d +
      '" stroke="' +
      colors[j] +
      '" stroke-width="2.3" stroke-linejoin="round" fill="none"/>';
    if (points.length) {
      const [t, v] = points.at(-1);
      s += '<circle cx="' + x(t) + '" cy="' + y(v) + '" r="3.7" fill="' + colors[j] + '"/>';
    }
  });
  svg.innerHTML = s;
}
function draw() {
  chart("signal", ["Vibration"], ["#2d59d4"], Number(data.VLimit) || 7.1);
  chart("group", ["VMin", "VMax", "VAvg"], ["#008373", "#c27c23", "#2d59d4"]);
}
window.addEventListener("resize", draw);
const mapOnly = new URLSearchParams(location.search).get("map") === "1";
if (mapOnly) document.body.classList.add("mapOnly");
switchTab(mapOnly ? "logistics" : "overview");
loadItems().then(() => {
  if (!mapOnly) loadHistory();
});
setInterval(loadItems, 1000);
if (!mapOnly) setInterval(loadHistory, 4000);
