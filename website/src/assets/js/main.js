/* VyomGrid — interactions: decision-graph canvas, scroll reveal, agent loop, counters */

(() => {
  const prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---- nav scroll state ---- */
  const nav = document.getElementById("nav");
  if (nav) {
    const onScroll = () => nav.classList.toggle("scrolled", window.scrollY > 24);
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
  }

  /* ---- scroll reveal ---- */
  const revealEls = document.querySelectorAll(".reveal");
  if (revealEls.length) {
    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          if (e.isIntersecting) {
            e.target.classList.add("visible");
            io.unobserve(e.target);
          }
        }
      },
      { threshold: 0.12, rootMargin: "0px 0px -6% 0px" }
    );
    revealEls.forEach((el) => io.observe(el));
  }

  /* ---- animated counters ---- */
  const counters = document.querySelectorAll(".stat-num[data-count]");
  if (counters.length) {
    const cio = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          if (!e.isIntersecting) continue;
          cio.unobserve(e.target);
          const target = Number(e.target.dataset.count);
          if (prefersReduced) { e.target.textContent = String(target); continue; }
          const t0 = performance.now();
          const dur = 1400;
          const tick = (t) => {
            const p = Math.min((t - t0) / dur, 1);
            const eased = 1 - Math.pow(1 - p, 3);
            e.target.textContent = String(Math.round(target * eased));
            if (p < 1) requestAnimationFrame(tick);
          };
          requestAnimationFrame(tick);
        }
      },
      { threshold: 0.6 }
    );
    counters.forEach((el) => cio.observe(el));
  }

  /* ---- card cursor glow ---- */
  document.querySelectorAll(".card").forEach((card) => {
    card.addEventListener("pointermove", (ev) => {
      const r = card.getBoundingClientRect();
      card.style.setProperty("--mx", `${ev.clientX - r.left}px`);
      card.style.setProperty("--my", `${ev.clientY - r.top}px`);
    });
  });

  /* ---- hero: decision-graph particle canvas ---- */
  const canvas = document.getElementById("graph-canvas");
  if (canvas && !prefersReduced) {
    const ctx = canvas.getContext("2d");
    let w = 0, h = 0, dpr = 1, nodes = [], raf = 0;
    const mouse = { x: -9999, y: -9999 };
    const LINK_DIST = 150;

    const resize = () => {
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      w = canvas.clientWidth; h = canvas.clientHeight;
      canvas.width = w * dpr; canvas.height = h * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const count = Math.min(Math.floor((w * h) / 16000), 110);
      nodes = Array.from({ length: count }, () => ({
        x: Math.random() * w,
        y: Math.random() * h,
        vx: (Math.random() - 0.5) * 0.35,
        vy: (Math.random() - 0.5) * 0.35,
        r: 1.2 + Math.random() * 1.8,
        hue: Math.random() < 0.5 ? "124,108,255" : "56,225,255",
      }));
    };

    const step = () => {
      ctx.clearRect(0, 0, w, h);
      for (const n of nodes) {
        n.x += n.vx; n.y += n.vy;
        if (n.x < -20) n.x = w + 20; else if (n.x > w + 20) n.x = -20;
        if (n.y < -20) n.y = h + 20; else if (n.y > h + 20) n.y = -20;

        const dx = n.x - mouse.x, dy = n.y - mouse.y;
        const md = Math.hypot(dx, dy);
        if (md < 130 && md > 0.1) {
          n.x += (dx / md) * 0.6;
          n.y += (dy / md) * 0.6;
        }
      }
      for (let i = 0; i < nodes.length; i++) {
        const a = nodes[i];
        for (let j = i + 1; j < nodes.length; j++) {
          const b = nodes[j];
          const d = Math.hypot(a.x - b.x, a.y - b.y);
          if (d < LINK_DIST) {
            const alpha = (1 - d / LINK_DIST) * 0.32;
            ctx.strokeStyle = `rgba(124,108,255,${alpha})`;
            ctx.lineWidth = 1;
            ctx.beginPath();
            ctx.moveTo(a.x, a.y);
            ctx.lineTo(b.x, b.y);
            ctx.stroke();
          }
        }
      }
      for (const n of nodes) {
        ctx.fillStyle = `rgba(${n.hue},0.85)`;
        ctx.beginPath();
        ctx.arc(n.x, n.y, n.r, 0, Math.PI * 2);
        ctx.fill();
      }
      raf = requestAnimationFrame(step);
    };

    canvas.parentElement.addEventListener("pointermove", (ev) => {
      const r = canvas.getBoundingClientRect();
      mouse.x = ev.clientX - r.left;
      mouse.y = ev.clientY - r.top;
    });
    canvas.parentElement.addEventListener("pointerleave", () => {
      mouse.x = -9999; mouse.y = -9999;
    });

    const vis = new IntersectionObserver((entries) => {
      for (const e of entries) {
        if (e.isIntersecting) { if (!raf) raf = requestAnimationFrame(step); }
        else { cancelAnimationFrame(raf); raf = 0; }
      }
    });
    vis.observe(canvas);

    window.addEventListener("resize", resize, { passive: true });
    resize();
    raf = requestAnimationFrame(step);
  }

  /* ---- agent loop diagram ---- */
  const diagram = document.getElementById("loop-diagram");
  if (diagram) {
    const nodeEls = [...diagram.querySelectorAll(".loop-node")];
    const pulse = document.getElementById("loop-pulse");
    const CX = 300, CY = 300, R = 218;

    const place = () => {
      const size = diagram.clientWidth;
      const scale = size / 600;
      for (const el of nodeEls) {
        const rad = ((Number(el.dataset.angle) - 90) * Math.PI) / 180;
        el.style.left = `${300 * scale + Math.cos(rad) * R * scale}px`;
        el.style.top = `${300 * scale + Math.sin(rad) * R * scale}px`;
      }
    };
    place();
    window.addEventListener("resize", place, { passive: true });

    if (!prefersReduced && pulse) {
      let active = -1;
      const dur = 9000; // full revolution
      const orbit = (t) => {
        const p = (t % dur) / dur;
        const ang = p * Math.PI * 2 - Math.PI / 2;
        pulse.setAttribute("cx", String(CX + Math.cos(ang) * R));
        pulse.setAttribute("cy", String(CY + Math.sin(ang) * R));
        const idx = Math.floor(p * 6) % 6;
        if (idx !== active) {
          active = idx;
          nodeEls.forEach((el, i) => el.classList.toggle("lit", i === idx));
        }
        requestAnimationFrame(orbit);
      };
      requestAnimationFrame(orbit);
    } else {
      nodeEls.forEach((el) => el.classList.add("lit"));
    }
  }

  /* ---- early-access modal ---- */
  const modal = document.getElementById("access-modal");
  if (modal) {
    const firstInput = modal.querySelector("input");
    let lastFocus = null;

    const openModal = () => {
      lastFocus = document.activeElement;
      modal.classList.add("open");
      modal.setAttribute("aria-hidden", "false");
      document.body.style.overflow = "hidden";
      setTimeout(() => firstInput && firstInput.focus(), 120);
    };
    const closeModal = () => {
      modal.classList.remove("open");
      modal.setAttribute("aria-hidden", "true");
      document.body.style.overflow = "";
      if (lastFocus) lastFocus.focus();
    };

    document.querySelectorAll("[data-open-modal]").forEach((btn) => {
      btn.addEventListener("click", openModal);
    });
    modal.querySelectorAll("[data-close-modal]").forEach((el) => {
      el.addEventListener("click", closeModal);
    });
    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape" && modal.classList.contains("open")) closeModal();
    });

    const form = document.getElementById("access-form");
    if (form) {
      form.addEventListener("submit", (ev) => {
        ev.preventDefault();
        const data = new FormData(form);
        const name = (data.get("name") || "").toString().trim();
        const email = (data.get("email") || "").toString().trim();
        const company = (data.get("company") || "").toString().trim();
        const message = (data.get("message") || "").toString().trim();
        const subject = `Early access request — ${name}${company ? ` (${company})` : ""}`;
        const body = [
          `Name: ${name}`,
          `Email: ${email}`,
          company ? `Company: ${company}` : null,
          "",
          message || "(no message)",
        ].filter((l) => l !== null).join("\n");
        window.location.href =
          `mailto:mikhil.shetty@vyomgrid.com?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
        closeModal();
      });
    }
  }

  /* ---- copy-to-clipboard email ---- */
  document.querySelectorAll("[data-copy]").forEach((btn) => {
    const original = btn.textContent;
    btn.addEventListener("click", async () => {
      const text = btn.dataset.copy;
      try {
        await navigator.clipboard.writeText(text);
      } catch {
        const ta = document.createElement("textarea");
        ta.value = text;
        document.body.appendChild(ta);
        ta.select();
        document.execCommand("copy");
        ta.remove();
      }
      btn.classList.add("copied");
      btn.textContent = "Copied!";
      setTimeout(() => {
        btn.classList.remove("copied");
        btn.textContent = original;
      }, 1600);
    });
  });
})();
