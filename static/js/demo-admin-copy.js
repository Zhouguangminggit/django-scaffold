document.querySelectorAll("[data-copy-demo]").forEach((button) => {
    button.addEventListener("click", async () => {
        const input = document.getElementById(button.dataset.copyDemo);
        const status = document.getElementById("demo-copy-status");
        try {
            await navigator.clipboard.writeText(input.value);
            status.textContent = button.textContent.replace("复制", "") + "已复制";
        } catch {
            input.focus();
            input.select();
            status.textContent = "已选中文本，请使用系统快捷键或复制菜单。";
        }
    });
});
