import { templates } from "./template_registry.js";

const grid = document.querySelector(".gallery-grid");
const frame = document.querySelector(".preview-frame");
const title = document.querySelector(".preview-title");
const durationLabel = document.querySelector(".duration-label");
const seek = document.querySelector("#seek");
const timeLabel = document.querySelector(".time-label");
const speed = document.querySelector("#speed");
let active = templates[0];
let ticker = null;

function populate() {
  grid.innerHTML = "";
  templates.forEach((template) => {
    const a = document.createElement("a");
    a.href = "#";
    a.className = "template-card";
    a.innerHTML = `<strong>${template.name}</strong><br><span>${template.duration.toFixed(1)}s</span>`;
    a.addEventListener("click", (event) => {
      event.preventDefault();
      loadTemplate(template);
    });
    grid.appendChild(a);
  });
}

function timeline() {
  return frame.contentWindow && frame.contentWindow.__templateLabTimeline;
}

function syncDisplay() {
  const tl = timeline();
  if (!tl) return;
  const t = tl.time();
  seek.value = String(t);
  timeLabel.textContent = `${t.toFixed(2)}s`;
}

function loadTemplate(template) {
  active = template;
  frame.src = template.path;
  title.textContent = template.name;
  durationLabel.textContent = `${template.duration.toFixed(1)}s`;
  seek.max = String(template.duration);
  seek.value = "0";
  document.querySelector(".composition-link").href = template.path;
}

document.querySelector("#play").addEventListener("click", () => {
  const tl = timeline();
  if (!tl) return;
  tl.timeScale(Number(speed.value));
  tl.play();
});

document.querySelector("#pause").addEventListener("click", () => timeline()?.pause());
document.querySelector("#restart").addEventListener("click", () => timeline()?.restart());
document.querySelector("#debug").addEventListener("click", () => {
  frame.contentDocument?.body.classList.toggle("debug");
});

speed.addEventListener("change", () => {
  const tl = timeline();
  if (tl) tl.timeScale(Number(speed.value));
});

seek.addEventListener("input", () => {
  const tl = timeline();
  if (!tl) return;
  tl.pause().time(Number(seek.value));
  syncDisplay();
});

frame.addEventListener("load", () => {
  const wait = setInterval(() => {
    if (timeline()) {
      clearInterval(wait);
      timeline().pause().time(0);
      syncDisplay();
    }
  }, 50);
});

populate();
loadTemplate(active);
ticker = window.setInterval(syncDisplay, 80);
