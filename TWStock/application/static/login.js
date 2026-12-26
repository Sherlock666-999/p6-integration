"use strict";

const passwordField = document.querySelector("#password");
const visibilityButton = document.querySelector("#password-visibility");

if (passwordField && visibilityButton) {
  visibilityButton.hidden = false;
  visibilityButton.onclick = () => {
    const revealing = passwordField.type === "password";
    passwordField.type = revealing ? "text" : "password";
    visibilityButton.textContent = revealing ? "隱藏" : "顯示";
  };
}

function streamLoginChart(chart) {
  const reveal = chart.querySelector(".trace-reveal");
  const line = chart.querySelector(".trace-line");
  const tip = chart.querySelector(".trace-tip");
  const bars = Array.from(chart.querySelectorAll(".trace-bar"));
  const heights = bars.map(bar => Number(bar.getAttribute("height")));
  const desktopMotion = matchMedia("(min-width: 741px) and (prefers-reduced-motion: no-preference)");
  const step = 30;
  const stepMs = 740;
  const baseline = 235;
  const chartTip = 705;
  let track;
  let lastFrame = null;
  let frameId = null;
  let progress = 0;
  let rising = false;
  let tick = 0;

  function nextHeight() {
    const last = heights.at(-1);
    if (last >= 200) rising = false;
    if (last <= 48) rising = true;
    const cadence = [9, -5, 13, 7, -9, 15, 4, -6];
    const delta = cadence[tick++ % cadence.length] * (rising ? 1 : -1);
    return Math.min(212, Math.max(34, last + delta));
  }

  function drawColumns() {
    const points = heights.map((height, index) => {
      const x = 15 + step * index;
      const bar = bars[index];
      bar.setAttribute("x", x - 9);
      bar.setAttribute("y", baseline - height);
      bar.setAttribute("height", height);
      return x + "," + (baseline - 8 - height);
    });
    line.setAttribute("points", points.join(" "));
  }

  function animate(now) {
    const elapsed = lastFrame === null ? 0 : now - lastFrame;
    lastFrame = now;
    progress += Math.min(elapsed, 80) / stepMs;
    if (progress >= 1) {
      progress -= 1;
      heights.shift();
      heights.push(nextHeight());
      drawColumns();
    }
    track.setAttribute("transform", "translate(" + (-progress * step) + " 0)");
    const before = heights.at(-2);
    const after = heights.at(-1);
    tip.setAttribute("cx", chartTip);
    tip.setAttribute("cy", baseline - 8 - (before + (after - before) * progress));
    frameId = requestAnimationFrame(animate);
  }

  function stop() {
    if (frameId !== null) cancelAnimationFrame(frameId);
    frameId = null;
    lastFrame = null;
  }

  function resume() {
    if (!desktopMotion.matches || document.hidden) {
      stop();
      return;
    }
    if (!track || frameId !== null) return;
    frameId = requestAnimationFrame(animate);
  }

  function start() {
    if (track || !desktopMotion.matches) return;
    track = document.createElementNS(chart.namespaceURI, "g");
    track.classList.add("trace-track");
    const incoming = bars.at(-1).cloneNode();
    incoming.removeAttribute("style");
    bars.push(incoming);
    heights.push(nextHeight());
    chart.setAttribute("data-streaming", "true");
    track.append(...bars, line);
    chart.insertBefore(track, tip.parentNode);
    chart.append(tip);
    drawColumns();
    resume();
  }

  function sync() {
    if (track || !desktopMotion.matches) {
      resume();
      return;
    }
    const intro = reveal.getAnimations().find(item => item.animationName === "trace-follow");
    if (intro && intro.playState !== "finished") intro.finished.then(start, () => {});
    else start();
  }

  document.addEventListener("visibilitychange", sync);
  desktopMotion.addEventListener("change", sync);
  sync();
}

const loginChart = document.querySelector(".trace-chart");
if (loginChart) streamLoginChart(loginChart);
