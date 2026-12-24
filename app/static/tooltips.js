/* Accessible `?` toggletips following Modern Web Guidance (popover="hint", interestfor + popovertarget, WCAG 1.4.13). */
(() => {
  "use strict";

  const VIEWPORT_MARGIN = 12;
  const GAP = 8;

  // Feature-detect whether popover="hint" is natively supported; fallback to "auto" on beforetoggle.
  const probe = document.createElement("div");
  probe.setAttribute("popover", "hint");
  const supportsHint = probe.popover === "hint";
  const supportsPopover = Object.hasOwn(HTMLElement.prototype, "popover");
  const supportsInterest = "interestForElement" in HTMLButtonElement.prototype;

  if (supportsPopover && !supportsHint) {
    document.addEventListener(
      "beforetoggle",
      (event) => {
        const target = event.target;
        if (!(target instanceof HTMLElement)) return;
        const isToggletip =
          target.getAttribute("popover") === "hint" &&
          document.querySelector(`[popovertarget="${CSS.escape(target.id)}"]`);
        if (event.newState === "open" && isToggletip) {
          target.popover = "auto";
        }
      },
      true
    );
  }

  function positionTooltip(trigger, tip) {
    if (!trigger || !tip) return;
    const tRect = trigger.getBoundingClientRect();
    // Temporarily measure rendered box while visible
    const tipWidth = tip.offsetWidth || 256;
    const tipHeight = tip.offsetHeight || 64;

    let left = tRect.left + tRect.width / 2 - tipWidth / 2;
    left = Math.max(VIEWPORT_MARGIN, Math.min(left, window.innerWidth - tipWidth - VIEWPORT_MARGIN));

    // Prefer above the trigger; flip below if there is not enough room above.
    let top = tRect.top - tipHeight - GAP;
    let placement = "top";
    if (top < VIEWPORT_MARGIN) {
      top = Math.min(tRect.bottom + GAP, window.innerHeight - tipHeight - VIEWPORT_MARGIN);
      placement = "bottom";
    }

    tip.style.left = `${Math.round(left)}px`;
    tip.style.top = `${Math.round(top)}px`;
    tip.dataset.placement = placement;
  }

  function openTip(trigger, tip) {
    // Close any other open help tooltips first.
    document.querySelectorAll(".help-tip-popover").forEach((other) => {
      if (other !== tip) closeTip(other);
    });

    if (supportsPopover) {
      if (!tip.matches(":popover-open")) {
        tip.showPopover();
      }
    } else {
      tip.classList.add(":popover-open");
    }
    positionTooltip(trigger, tip);
    trigger.setAttribute("aria-expanded", "true");
  }

  function closeTip(tip) {
    if (!tip) return;
    if (supportsPopover) {
      if (tip.matches(":popover-open")) {
        tip.hidePopover();
      }
    } else {
      tip.classList.remove(":popover-open");
    }
    const triggers = document.querySelectorAll(
      `[interestfor="${CSS.escape(tip.id)}"], [popovertarget="${CSS.escape(tip.id)}"]`
    );
    triggers.forEach((tr) => tr.setAttribute("aria-expanded", "false"));
  }

  // Keep aria-expanded and placement in sync with native popover toggle events (capture phase).
  document.addEventListener(
    "toggle",
    (event) => {
      const target = event.target;
      if (!(target instanceof HTMLElement) || !target.classList.contains("help-tip-popover")) {
        return;
      }
      const isOpen = event.newState === "open";
      const trigger = document.querySelector(
        `[popovertarget="${CSS.escape(target.id)}"], [interestfor="${CSS.escape(target.id)}"]`
      );
      if (trigger) {
        trigger.setAttribute("aria-expanded", String(isOpen));
        if (isOpen) {
          positionTooltip(trigger, target);
        }
      }
    },
    true
  );

  // Dismiss any open tooltip with Escape (WCAG 1.4.13 Dismissible).
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      document.querySelectorAll(".help-tip-popover").forEach((tip) => closeTip(tip));
    }
  });

  // Reposition active tooltip on resize/scroll so it stays clamped inside viewport.
  const repositionOpen = () => {
    document.querySelectorAll(".help-tip-popover").forEach((tip) => {
      const isOpen = supportsPopover
        ? tip.matches(":popover-open")
        : tip.classList.contains(":popover-open");
      if (!isOpen) return;
      const trigger = document.querySelector(
        `[popovertarget="${CSS.escape(tip.id)}"], [interestfor="${CSS.escape(tip.id)}"]`
      );
      if (trigger) positionTooltip(trigger, tip);
    });
  };
  window.addEventListener("resize", repositionOpen, { passive: true });
  window.addEventListener("scroll", repositionOpen, { passive: true, capture: true });

  function wire(root = document) {
    const triggers = root.querySelectorAll("button[data-help-tip]");
    triggers.forEach((trigger) => {
      if (trigger.dataset.tipWired === "1") return;
      trigger.dataset.tipWired = "1";

      const tipId = trigger.getAttribute("popovertarget") || trigger.getAttribute("interestfor");
      if (!tipId) return;
      const tip = document.getElementById(tipId);
      if (!tip) return;

      if (!tip.hasAttribute("role")) {
        tip.setAttribute("role", "tooltip");
      }
      if (!trigger.hasAttribute("aria-expanded")) {
        trigger.setAttribute("aria-expanded", "false");
      }

      // When native popover is absent, toggle manually on click.
      if (!supportsPopover) {
        trigger.addEventListener("click", (e) => {
          e.preventDefault();
          e.stopPropagation();
          const isOpen = tip.classList.contains(":popover-open");
          if (isOpen) closeTip(tip);
          else openTip(trigger, tip);
        });
      }

      // Hover & focus preview fallback when native interest invokers are unsupported.
      if (!supportsInterest) {
        let hideTimer = null;
        const scheduleClose = () => {
          clearTimeout(hideTimer);
          hideTimer = setTimeout(() => closeTip(tip), 140);
        };
        const cancelClose = () => clearTimeout(hideTimer);

        trigger.addEventListener("mouseenter", () => {
          cancelClose();
          openTip(trigger, tip);
        });
        trigger.addEventListener("mouseleave", scheduleClose);
        trigger.addEventListener("focus", () => {
          cancelClose();
          openTip(trigger, tip);
        });
        trigger.addEventListener("blur", scheduleClose);

        // WCAG 1.4.13 Hoverable: pointer can move over the tooltip itself without dismissing.
        tip.addEventListener("mouseenter", cancelClose);
        tip.addEventListener("mouseleave", scheduleClose);
      }
    });
  }

  let uidCounter = 0;
  function createToggletip(text, label) {
    uidCounter += 1;
    const tipId = `dyn-help-tip-${uidCounter}`;
    const wrap = document.createElement("span");
    wrap.className = "inline-flex items-center align-middle";

    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "help-tip-btn";
    btn.dataset.helpTip = "1";
    btn.setAttribute("interestfor", tipId);
    btn.setAttribute("popovertarget", tipId);
    btn.setAttribute("popovertargetaction", "show");
    btn.setAttribute("aria-label", `${label} 도움말`);
    btn.textContent = "?";

    const tip = document.createElement("div");
    tip.id = tipId;
    tip.setAttribute("popover", "hint");
    tip.setAttribute("role", "tooltip");
    tip.className = "help-tip-popover";
    tip.textContent = text;

    wrap.append(btn, tip);
    wire(wrap);
    return wrap;
  }

  document.addEventListener("DOMContentLoaded", () => wire(document));

  window.DocuLensTooltips = {
    wire,
    createToggletip,
  };
})();
