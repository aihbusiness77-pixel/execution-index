// ========================================================================
// Execution Index — Neo-Flux Interactive Effects
// Counter animations, cursor glow, scroll reveals, progress bars
// ========================================================================

(function () {
  "use strict";

  // --- Cursor glow follower ---
  const cursorGlow = document.createElement("div");
  cursorGlow.className = "cursor-glow";
  document.body.appendChild(cursorGlow);

  document.addEventListener("mousemove", (e) => {
    cursorGlow.style.left = e.clientX + "px";
    cursorGlow.style.top = e.clientY + "px";
    cursorGlow.classList.add("visible");
  });

  document.addEventListener("mouseleave", () => {
    cursorGlow.classList.remove("visible");
  });

  // --- Counter animation ---
  function animateCounter(element, target, duration = 1500) {
    const start = 0;
    const startTime = performance.now();

    function update(currentTime) {
      const elapsed = currentTime - startTime;
      const progress = Math.min(elapsed / duration, 1);

      // Ease out cubic
      const ease = 1 - Math.pow(1 - progress, 3);
      const current = Math.floor(start + (target - start) * ease);

      element.textContent = current.toLocaleString();

      if (progress < 1) {
        requestAnimationFrame(update);
      } else {
        element.textContent = target.toLocaleString();
      }
    }

    requestAnimationFrame(update);
  }

  // --- Intersection Observer for counters and reveals ---
  const observerOptions = {
    threshold: 0.15,
    rootMargin: "0px 0px -50px 0px",
  };

  const observer = new IntersectionObserver((entries) => {
    entries.forEach((entry) => {
      if (entry.isIntersecting) {
        const el = entry.target;

        // Counter animation
        if (el.dataset.countTarget) {
          const target = parseInt(el.dataset.countTarget, 10);
          if (!el.dataset.animated) {
            el.dataset.animated = "1";
            animateCounter(el, target);
          }
        }

        // Reveal animation
        if (el.classList.contains("reveal")) {
          el.classList.add("visible");
        }

        observer.unobserve(el);
      }
    });
  }, observerOptions);

  // Observe all counters
  document.querySelectorAll("[data-count-target]").forEach((el) => {
    observer.observe(el);
  });

  // Observe all reveal elements
  document.querySelectorAll(".reveal").forEach((el) => {
    observer.observe(el);
  });

  // --- Progress bar animation for estimate ---
  function animateProgressBar(barElement, targetPercent) {
    const track = barElement.parentElement;
    if (!track) return;

    // Show track
    track.style.display = "block";

    // Animate width
    requestAnimationFrame(() => {
      barElement.style.width = targetPercent + "%";
    });
  }

  // Expose for use by app.js estimate calculation
  window.ExecutionIndex = window.ExecutionIndex || {};
  window.ExecutionIndex.animateProgressBar = animateProgressBar;
  window.ExecutionIndex.animateCounter = animateCounter;

})();
