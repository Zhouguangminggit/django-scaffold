/* 通用交互逻辑。
 * 1) 确认弹窗：window.confirmDialog(options) 返回 Promise<boolean>
 * 2) 消息提示：右上角浮层 Toast，滑入后展示 3 秒渐隐；window.showToast(text, level) 供异步场景调用
 */
(function () {
  "use strict";

  // ----------------------------- 确认弹窗 -----------------------------
  const modal = document.querySelector("[data-confirm-modal]");

  function confirmDialog(options) {
    options = options || {};
    if (!modal) {
      // 兜底：无自定义弹窗时使用原生 confirm
      return Promise.resolve(window.confirm(options.message || "确定要执行该操作吗？"));
    }

    const titleEl = modal.querySelector("[data-confirm-title]");
    const messageEl = modal.querySelector("[data-confirm-message]");
    const okBtn = modal.querySelector("[data-confirm-ok]");
    const cancelBtn = modal.querySelector("[data-confirm-cancel]");

    if (titleEl) titleEl.textContent = options.title || "确认操作";
    if (messageEl) messageEl.textContent = options.message || "确定要执行该操作吗？";
    if (okBtn) okBtn.textContent = options.okText || "确定";
    if (cancelBtn) cancelBtn.textContent = options.cancelText || "取消";

    return new Promise((resolve) => {
      function open() {
        modal.classList.remove("hidden");
        modal.classList.add("flex");
      }
      function close(result) {
        modal.classList.add("hidden");
        modal.classList.remove("flex");
        okBtn.removeEventListener("click", onOk);
        cancelBtn.removeEventListener("click", onCancel);
        modal.removeEventListener("click", onBackdrop);
        document.removeEventListener("keydown", onKeydown);
        resolve(result);
      }
      function onOk() { close(true); }
      function onCancel() { close(false); }
      function onBackdrop(event) { if (event.target === modal) close(false); }
      function onKeydown(event) { if (event.key === "Escape") close(false); }

      okBtn.addEventListener("click", onOk);
      cancelBtn.addEventListener("click", onCancel);
      modal.addEventListener("click", onBackdrop);
      document.addEventListener("keydown", onKeydown);
      open();
    });
  }

  window.confirmDialog = confirmDialog;

  // 为带有 data-confirm 的元素自动绑定确认行为
  document.addEventListener("click", function (event) {
    const trigger = event.target.closest("[data-confirm]");
    if (!trigger) return;
    event.preventDefault();
    confirmDialog({ message: trigger.getAttribute("data-confirm") }).then(function (ok) {
      if (!ok) return;
      const href = trigger.getAttribute("href");
      if (href) window.location.href = href;
      else if (trigger.form) trigger.form.submit();
    });
  });

  // ----------------------------- 消息提示 -----------------------------
  // 右上角浮层 Toast：服务端 templates/includes/messages.html 渲染 [data-toast]，
  // 本脚本只负责计时淡出；window.showToast(text, level) 复用同一结构，
  // 供 fetch / htmx 等异步场景使用。基类取自 data-alert-base（内核自适应）。
  const toastRoot = document.querySelector("[data-toast-root]");
  const TOAST_VISIBLE_MS = 3000;
  const TOAST_LEAVE_MS = 300;
  const TOAST_ITEM_CLASSES =
    "toast-card pointer-events-auto flex w-auto min-w-48 max-w-sm items-center justify-start gap-2.5 " +
    "rounded-box px-4 py-2.5 text-start text-sm leading-relaxed shadow-lg";
  const TOAST_ICONS = {
    info: '<svg class="size-5 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2" aria-hidden="true"><path stroke-linecap="round" stroke-linejoin="round" d="M11.25 11.25l.041-.02a.75.75 0 011.063.852l-.708 2.836a.75.75 0 001.063.853l.041-.021M21 12a9 9 0 11-18 0 9 9 0 0118 0zm-9-3.75h.008v.008H12V8.25z"/></svg>',
    success:
      '<svg class="size-5 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2" aria-hidden="true"><path stroke-linecap="round" stroke-linejoin="round" d="M9 12.75L11.25 15 15 10.5M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/></svg>',
    warning:
      '<svg class="size-5 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2" aria-hidden="true"><path stroke-linecap="round" stroke-linejoin="round" d="M12 9v3.75m0 3.75h.008H12zM21.5 19.5h-19L12 3l9.5 16.5z"/></svg>',
    error:
      '<svg class="size-5 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2" aria-hidden="true"><path stroke-linecap="round" stroke-linejoin="round" d="M9.75 9.75l4.5 4.5m0-4.5l-4.5 4.5M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/></svg>',
  };

  function dismissToast(el) {
    if (!el || el.classList.contains("is-leaving")) return;
    el.classList.add("is-leaving");
    window.setTimeout(function () {
      el.remove();
    }, TOAST_LEAVE_MS);
  }

  function scheduleToast(el) {
    // 点击立即关闭，便于用户跳过等待
    el.addEventListener("click", function () {
      dismissToast(el);
    });
    window.setTimeout(function () {
      dismissToast(el);
    }, TOAST_VISIBLE_MS);
  }

  function showToast(text, level) {
    if (!toastRoot) return null;
    const key = TOAST_ICONS[level] ? level : "info";
    const base = toastRoot.getAttribute("data-alert-base") || "alert";
    const el = document.createElement("div");
    el.setAttribute("role", "alert");
    el.className = base + " alert-" + key + " " + TOAST_ITEM_CLASSES;
    el.innerHTML = TOAST_ICONS[key];
    const span = document.createElement("span");
    span.textContent = text == null ? "" : String(text);
    el.appendChild(span);
    toastRoot.appendChild(el);
    scheduleToast(el);
    return el;
  }

  window.showToast = showToast;

  if (toastRoot) {
    toastRoot.querySelectorAll("[data-toast]").forEach(scheduleToast);
  }
})();
